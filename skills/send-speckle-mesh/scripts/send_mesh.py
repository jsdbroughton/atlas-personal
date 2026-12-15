"""Publish one triangle mesh to a Speckle project as a bundle version.

The mesh JSON is metres. ``pos`` is xyz floats, ``idx`` is three indices per
triangle, ``nrm`` and ``col`` (rgb 0–1) are optional and match ``pos``.

``--up z`` is x-forward, y-right, z-up. Speckle is Y-up, so that flag maps
x' = y, y' = z, z' = x. The matrix has det +1, so winding stays outward.

Auth is the Speckle Manager account for the host. The token is never printed.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from specklepy.api.client import SpeckleClient
from specklepy.api.credentials import get_local_accounts
from specklepy.api.enums import ModelIngestionStatus
from specklepy.api.inputs.model_inputs import CreateModelInput
from specklepy.api.inputs.project_inputs import ProjectModelsFilter
from specklepy.api.operations import send3
from specklepy.bundle.builder import BundleBuilder
from specklepy.bundle.envelope_writer import Producer
from specklepy.bundle.send import SendOptions
from specklepy.objects.geometry import Mesh


def argb(r: int, g: int, b: int, a: int = 255) -> int:
    value = ((a & 255) << 24) | ((r & 255) << 16) | ((g & 255) << 8) | (b & 255)
    return value - 2**32 if value >= 2**31 else value


def byte(channel: float) -> int:
    return max(0, min(255, int(round(channel * 255))))


def redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def load_mesh(path: str, up: str) -> Mesh:
    with open(path) as handle:
        data = json.load(handle)
    pos = data["pos"]
    idx = data["idx"]
    nrm = data.get("nrm") or []
    col = data.get("col") or []
    if len(pos) % 3 != 0 or len(idx) % 3 != 0:
        raise SystemExit("pos and idx must be multiples of 3")
    verts = len(pos) // 3
    if idx and (min(idx) < 0 or max(idx) >= verts):
        raise SystemExit("idx points outside pos")
    if nrm and len(nrm) != len(pos):
        raise SystemExit("nrm must match pos")
    if col and len(col) != len(pos):
        raise SystemExit("col must match pos")

    out_pos: list[float] = []
    out_nrm: list[float] = []
    for i in range(0, len(pos), 3):
        x, y, z = pos[i], pos[i + 1], pos[i + 2]
        if up == "z":
            out_pos.extend((y, z, x))
        else:
            out_pos.extend((x, y, z))
    for i in range(0, len(nrm), 3):
        x, y, z = nrm[i], nrm[i + 1], nrm[i + 2]
        if up == "z":
            out_nrm.extend((y, z, x))
        else:
            out_nrm.extend((x, y, z))
    colors = [argb(byte(col[i]), byte(col[i + 1]), byte(col[i + 2])) for i in range(0, len(col), 3)]
    faces: list[int] = []
    for i in range(0, len(idx), 3):
        faces.extend((3, idx[i], idx[i + 1], idx[i + 2]))
    print(f"mesh tris={len(idx) // 3} verts={verts} up={up}")
    return Mesh(
        vertices=out_pos,
        faces=faces,
        colors=colors,
        vertexNormals=out_nrm,
        units="m",
    )


def account_for(host: str):
    host = host.rstrip("/")
    matches = [a for a in get_local_accounts() if (a.serverInfo.url or "").rstrip("/") == host]
    if not matches:
        raise SystemExit(f"no local account for {host}")
    chosen = next((a for a in matches if a.isDefault), matches[0])
    email = chosen.userInfo.email or ""
    print(f"account {email} @ {host}")
    return chosen


def find_or_create(client, project_id: str, model_id: str | None, model_name: str) -> str:
    if model_id:
        print(f"model {model_id}")
        return model_id
    found = client.model.get_models(
        project_id,
        models_limit=25,
        models_filter=ProjectModelsFilter(search=model_name),
    )
    for model in found.items:
        if model.name == model_name:
            print(f"model exists {model.id}")
            return model.id
    created = client.model.create(
        CreateModelInput(name=model_name, project_id=project_id)
    )
    print(f"model created {created.id}")
    return created.id


def poll(client, project_id: str, ingestion_id: str, secrets: list[str]) -> str | None:
    deadline = time.time() + 180
    last = None
    while time.time() < deadline:
        try:
            ingestion = client.model_ingestion.get_ingestion(project_id, ingestion_id)
        except Exception as error:
            print("ingestion poll:", redact(str(error), secrets)[:400])
            time.sleep(3)
            continue
        status = ingestion.status_data.status
        message = ingestion.status_data.progress_message
        if (status, message) != last:
            print(f"ingestion {status} {message or ''}".rstrip())
            last = (status, message)
        if status == ModelIngestionStatus.SUCCESS:
            return ingestion.status_data.version_id
        if status in (ModelIngestionStatus.FAILED, ModelIngestionStatus.CANCELLED):
            raise SystemExit(f"ingestion {status}")
        time.sleep(2)
    raise SystemExit("ingestion still running after 180s")


def publish(args: argparse.Namespace) -> None:
    host = args.host.rstrip("/")
    mesh = load_mesh(args.mesh, args.up)
    if args.check:
        print("check ok")
        return
    account = account_for(host)
    secrets = [account.token or "", account.refreshToken or ""]
    client = SpeckleClient(host=host)
    try:
        client.authenticate_with_account(account)
        project = client.project.get(args.project)
        print(f"project {project.name}")
        model_id = find_or_create(client, args.project, args.model_id, args.model)
        builder = BundleBuilder(Producer(args.producer, "1"), units="m")
        obj = builder.get_or_add_object(args.name)
        obj.set_properties(name=args.name, units="m")
        if args.color:
            r, g, b = (int(part) for part in args.color.split(","))
            obj.color = builder.get_or_add_color(argb(r, g, b))
        obj.add_geometry(mesh)
        result = send3(
            account,
            args.project,
            model_id,
            builder,
            SendOptions(message=args.message or args.name),
        )
        print(f"uploaded version={result.version_id} ingestion={result.ingestion_id}")
        version_id = poll(client, args.project, result.ingestion_id, secrets) or result.version_id
        print(f"{host}/projects/{args.project}/models/{model_id}")
        print(f"version {version_id}")
    except SystemExit:
        raise
    except Exception as error:
        print("send failed:", redact(f"{type(error).__name__}: {error}", secrets)[:800])
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Send one triangle mesh to Speckle")
    parser.add_argument("mesh", help="JSON with pos, idx, and optional nrm and col")
    parser.add_argument("--project", required=True)
    parser.add_argument("--model", default="Mesh", help="model name; created if missing")
    parser.add_argument("--model-id", help="send a version on this model")
    parser.add_argument("--host", default="https://app.speckle.systems")
    parser.add_argument("--up", choices=("y", "z"), default="y")
    parser.add_argument("--name", default="Mesh")
    parser.add_argument("--message")
    parser.add_argument("--producer", default="send-speckle-mesh")
    parser.add_argument("--color", help="object colour r,g,b in 0-255, optional")
    parser.add_argument("--check", action="store_true", help="validate the mesh and do not send")
    publish(parser.parse_args())


if __name__ == "__main__":
    main()
