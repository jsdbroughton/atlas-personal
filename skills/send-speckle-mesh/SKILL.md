---
name: send-speckle-mesh
description: >-
  Publish a triangle mesh to a Speckle project as a new model or a new
  version. Use when the user asks to send, upload, or publish a mesh,
  a figure, or other triangle geometry to Speckle.
---

# Send a mesh to Speckle

Publish one triangle mesh as a bundle version. Metres. The script reads the
local Speckle account for the host and does not print the token.

`$S` is the directory of this file.

```bash
uv run --python 3.11 --with 'specklepy[bundle]' \
  python "$S/scripts/send_mesh.py" --help
```

Mesh JSON: `pos` (xyz floats), `idx` (three indices per triangle), optional
`nrm` and `col` (rgb, 0–1). Lengths of `nrm` and `col` match `pos`.

```bash
uv run --python 3.11 --with 'specklepy[bundle]' \
  python "$S/scripts/send_mesh.py" mesh.json \
  --project PROJECT_ID \
  --model "Name" \
  --up z
```

`--model-id` adds a version on that model. Without it, an exact name match is
reused and any other name is created. `--up z` is x-forward, y-right, z-up;
the default `--up y` is already Speckle Y-up. `--check` validates and does
not send. Pass `--color` only for a mesh with no vertex colours. The object
colour multiplies vertex colours.

Done when the script prints the model URL after ingestion status `success`.
A `failed` or a still-running ingestion is the result to report, not a second
send. One mesh is one object, so colours that share a surface stay on that
mesh. File upload is a different path and is not this skill.
