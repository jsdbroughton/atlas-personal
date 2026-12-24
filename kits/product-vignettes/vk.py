#!/usr/bin/env python3
"""Product vignettes toolkit. Run from an event's vignettes/ folder.

  vk.py init <vignettes dir>   copy the kit, lift tools, example clip, SOUL.md and brief into a new event
  vk.py scan <dir>             look for emails, tokens and ids in lifted UI before it goes on screen
  vk.py reels [name ...]       splice reels.toml into pairs/<name>.mp4, check them, write pairs/qa/<name>.png
  vk.py ok <name>              sign off a reel after looking at its QA sheet
  vk.py deck <name>            Figma only: upload parts and the payload for deck.js (needs the sign-off)
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLACK_Y = 17  # frame-0 mean luma at or below this reads as black (limited-range black is 16)
CELL = (520, 420)
GAP = 8
PART = 9_000_000  # the browser file_upload tool takes 10 MB a call


def die(msg):
    sys.exit(f"vk: {msg}")


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def duration(path):
    return float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)))


def luma(path, t):
    out = run("ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(path), "-frames:v", "1", "-vf",
              "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-")
    return float(re.search(r"YAVG=([\d.]+)", out).group(1))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def manifest():
    if not Path("reels.toml").exists():
        die("no reels.toml here; run from the event's vignettes/ folder")
    m = tomllib.loads(Path("reels.toml").read_text())
    m.setdefault("dip", 0.5)
    m.setdefault("hold", 1.8)
    return m


def plan(m, reel):
    """Shots with cut points and where each starts in the reel. cut = settle + hold + dip."""
    shots, at, errs = [], 0.0, []
    for i, s in enumerate(reel["shots"]):
        clip, start, last = s["clip"], s.get("start", 0.0), i == len(reel["shots"]) - 1
        mp4, src = Path(f"{clip}.mp4"), Path(clip)
        if not mp4.exists():
            errs.append(f"{clip}.mp4 missing: render it (cd _kit && node render.mjs {clip} --workers 3)")
            continue
        newest = max((p.stat().st_mtime for p in src.rglob("*") if p.is_file()), default=0)
        if newest > mp4.stat().st_mtime:
            errs.append(f"{clip}.mp4 is older than {clip}/: re-render it")
        dur = duration(mp4)
        shot = {"clip": clip, "start": start, "dur": dur, "at": at}
        if not last:
            if "settle" not in s:
                errs.append(f"{clip}: a lead shot needs settle (when its last beat comes to rest)")
                continue
            if not start < s["settle"] <= dur:
                errs.append(f"{clip}: settle {s['settle']} must be after start {start} and within the file ({dur:.2f} s)")
            shot["settle"], shot["cut"] = s["settle"], round(s["settle"] + m["hold"] + m["dip"], 3)
            at += shot["cut"] - start - m["dip"]
        shots.append(shot)
    return shots, errs


def splice(m, name, shots):
    args, f, prev = [], "", ""
    for i, s in enumerate(shots):
        args += ["-i", f"{s['clip']}.mp4"]
        if "cut" in s:  # past the file's end, hold its last frame: the clip's designed resting state
            pad = max(0.0, s["cut"] - s["dur"]) + 0.5
            f += f"[{i}:v]tpad=stop_mode=clone:stop_duration={pad:.3f},trim={s['start']}:{s['cut']},setpts=PTS-STARTPTS[s{i}];"
        else:
            f += f"[{i}:v]trim=start={s['start']},setpts=PTS-STARTPTS[s{i}];"
        if i:
            off = s["at"]
            f += f"[{prev}][s{i}]xfade=transition=fadeblack:duration={m['dip']}:offset={off:.3f}[x{i}];"
        prev = f"x{i}" if i else "s0"
    f += f"[{prev}]scale=out_color_matrix=bt709,format=yuv420p[v]"
    out = Path("pairs") / f"{name}.mp4"
    run("ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", f, "-map", "[v]", "-c:v", "libx264",
        "-preset", "slow", "-crf", "16", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", "-an", str(out))
    return out


def sheet(m, name, out, shots):
    """Row 1: first frame (the deck thumbnail) and last frame (the loop seam).
    One row per join: settled, end of hold, mid-dip, next shot 0.9 s in."""
    dur, rows = duration(out), [[0.0, None]]
    for s in shots:
        if "cut" in s:
            rest = s["at"] + s["settle"] - s["start"]
            dip_at = rest + m["hold"]
            rows.append([rest, dip_at - 0.05, dip_at + m["dip"] / 2, dip_at + m["dip"] + 0.9])
    rows[0][1] = max(0.0, dur - 0.05)
    args, f, cells, n, w, h = [], "", [], 0, *CELL
    for r, row in enumerate(rows):
        for c in range(4):
            k = len(cells)
            t = row[c] if c < len(row) else None
            if t is None:
                f += f"color=c=0x202020:s={w}x{h}:d=1,trim=end_frame=1[c{k}];"
            else:
                args += ["-ss", f"{t:.3f}", "-i", str(out)]
                f += f"[{n}:v]scale={w}:{h},setsar=1,trim=end_frame=1[c{k}];"
                n += 1
            cells.append(f"{c * (w + GAP)}_{r * (h + GAP)}")
    f += "".join(f"[c{k}]" for k in range(len(cells))) + f"xstack=inputs={len(cells)}:layout={'|'.join(cells)}:fill=0x404040"
    png = Path("pairs/qa") / f"{name}.png"
    run("ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", f, "-frames:v", "1", str(png))
    return png, [[round(t, 2) if t is not None else None for t in row] for row in rows]


def versions():
    v = {"ffmpeg": run("ffmpeg", "-version").splitlines()[0]}
    try:
        v["chrome"] = run("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--version").strip()
    except (OSError, subprocess.CalledProcessError):
        v["chrome"] = "unknown"
    pp = Path("_kit/node_modules/puppeteer-core/package.json")
    v["puppeteer-core"] = json.loads(pp.read_text())["version"] if pp.exists() else "not installed"
    v["kit"] = Path("KIT").read_text().strip() if Path("KIT").exists() else "no KIT file"
    return v


def cmd_reels(names):
    m = manifest()
    reels = [r for r in m["reel"] if not names or r["name"] in names]
    if names and len(reels) != len(names):
        die(f"unknown reel in {names}")
    Path("pairs/qa").mkdir(parents=True, exist_ok=True)
    log = json.loads(Path("pairs/build.json").read_text()) if Path("pairs/build.json").exists() else {"reels": {}}
    failed = False
    for r in reels:
        shots, errs = plan(m, r)
        if errs:
            failed = True
            print(f"✗ {r['name']}\n  " + "\n  ".join(errs))
            continue
        out = splice(m, r["name"], shots)
        png, rows = sheet(m, r["name"], out, shots)
        y0, dur = luma(out, 0), duration(out)
        black = y0 <= BLACK_Y
        failed |= black
        log["reels"][r["name"]] = {
            "sha": sha(out), "seconds": round(dur, 2), "frame0_luma": round(y0, 1), "sheet_rows": rows,
            "shots": [{k: s[k] for k in ("clip", "start", "settle", "cut") if k in s} for s in shots]}
        mark = "✗" if black else "·"
        print(f"{mark} {out} {dur:.1f}s  frame 0 luma {y0:.1f}{'  BLACK: give the first shot a start offset' if black else ''}")
        print(f"  look at {png} (row 1: first and last frame; one row per join: settled, end of hold, mid-dip, next shot)")
    log["versions"] = versions()
    Path("pairs/build.json").write_text(json.dumps(log, indent=1) + "\n")
    if failed:
        sys.exit(1)


def cmd_ok(name):
    out = Path("pairs") / f"{name}.mp4"
    if not out.exists():
        die(f"{out} missing")
    Path(f"pairs/qa/{name}.ok").write_text(sha(out) + "\n")
    print(f"signed off {name} at {sha(out)}")


def cmd_deck(name):
    m = manifest()
    reel = next((r for r in m["reel"] if r["name"] == name), None) or die(f"no reel {name}")
    out, ok = Path("pairs") / f"{name}.mp4", Path(f"pairs/qa/{name}.ok")
    if not ok.exists() or ok.read_text().strip() != sha(out):
        die(f"look at pairs/qa/{name}.png first, then: vk.py ok {name}")
    deck = m.get("deck") or die("reels.toml has no [deck] table")
    parts, data = [], out.read_bytes()
    # inside the event folder: the browser upload tool only reads files in the session's folders
    tmp = Path("pairs/upload") / name
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for i in range(0, len(data), PART):
        p = tmp / f"{name}.mp4.part-{i // PART:02d}"
        p.write_bytes(data[i:i + PART])
        parts.append(str(p.resolve()))
    payload = {"file": deck["file"], "template": deck.get("template"), "slide": reel.get("slide"),
               "title": reel.get("title"), "video": f"{name}.mp4", "bytes": len(data), "style": deck.get("style", {})}
    print(json.dumps({"upload": parts, "place": payload}, indent=1, ensure_ascii=False))


def cmd_scan(d):
    pats = {"email": r"[\w.+-]+@[\w-]+\.[\w.]+", "token": r"eyJ[\w-]{12,}|\b(?:ghp|sk|pk)_[\w]{12,}",
            "uuid": r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "hex id": r"\b[0-9a-f]{10,}\b"}
    hits = 0
    for p in sorted(Path(d).rglob("*.html")):
        text = p.read_text(errors="ignore")
        for kind, pat in pats.items():
            found = sorted(set(re.findall(pat, text)))
            if found:
                hits += len(found)
                shown = ", ".join(x[:4] + "…" for x in found[:5])
                print(f"{p}: {len(found)} {kind}  {shown}")
    print("no hits" if not hits else "check each: names and ids from a real account must not reach the screen or a shared file")


def cmd_init(d):
    v = Path(d)
    if (v / "_kit").exists():
        die(f"{v}/_kit already exists")
    v.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "kit", v / "_kit")
    shutil.copytree(HERE / "lift", v / "_lift")
    shutil.copytree(HERE / "example", v / "_example")
    for f in (HERE / "SOUL.md", HERE / "templates/BRIEF.md", HERE / "templates/reels.toml"):
        if not (v / f.name).exists():
            shutil.copy(f, v / f.name)
    rev = run("git", "-C", str(HERE), "log", "-1", "--format=%h %ad", "--date=short", "--", ".").strip()
    (v / "KIT").write_text(f"product-vignettes {rev}\n")
    subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=v / "_kit", check=True)
    print(f"ready: {v} (kit {rev})")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmds = {"reels": lambda: cmd_reels(a[1:]), "ok": lambda: cmd_ok(a[1]), "deck": lambda: cmd_deck(a[1]),
            "scan": lambda: cmd_scan(a[1]), "init": lambda: cmd_init(a[1])}
    if not a or a[0] not in cmds:
        sys.exit(__doc__)
    cmds[a[0]]()
