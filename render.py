#!/usr/bin/env python3
"""Render one satisfying Short with the generator and re-encode it for YouTube.

Usage:
  python3 render.py --scene 8 --dur 30 --seed 12345 --out videos/2026-12-03-a-galton.mp4

Prints one JSON line with the scene key, the on-screen captions and the output path.
Writes 4 preview frames next to the output (…-p1.jpg … -p4.jpg) for a visual check;
do not commit those.
"""
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
GEN = ROOT / "generator" / "index.html"

ap = argparse.ArgumentParser()
ap.add_argument("--scene", type=int, required=True)
ap.add_argument("--dur", type=int, choices=[20, 30, 60], default=30)
ap.add_argument("--seed", type=int, required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()

out = Path(a.out).resolve()
out.parent.mkdir(parents=True, exist_ok=True)
raw = Path(tempfile.mkdtemp()) / "raw.mp4"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(GEN.as_uri())
    pg.wait_for_function("() => window.__app && window.__app.cur", timeout=30000)
    n = pg.evaluate("() => __app.nScenes")
    if not 0 <= a.scene < n:
        sys.exit(f"scene must be 0..{n-1}")
    pg.evaluate(f"() => {{ __app.dur = {a.dur}; __app.load({{seed:{a.seed}, type:{a.scene}}}) }}")
    info = pg.evaluate("""() => { const S = __app.cur;
        const c = k => typeof S.cap[k] === 'function' ? null : S.cap[k];
        return {key: S.key, hook: c('hook'), mid: c('mid'), end: c('end'), stat0: S.stat(0)[0]} }""")
    t = time.time()
    with pg.expect_download(timeout=900000) as d:
        pg.click("#bExp")
    d.value.save_as(str(raw))
    msg = pg.inner_text("#msg")
    b.close()
    if errs:
        sys.exit("page errors: " + "; ".join(errs))

# Re-encode: H.264 High + AAC, constant 60 fps, faststart. Smaller files, maximum compatibility.
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw),
    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M",
    "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "60",
    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)], check=True)

vdur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True, check=True).stdout.strip())
for i, f in enumerate([0.12, 0.4, 0.7, 0.97], 1):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(vdur * f), "-i", str(out), "-frames:v", "1",
                    "-vf", "scale=360:-1", str(out.with_name(out.stem + f"-p{i}.jpg"))], check=True)

size = out.stat().st_size
if size > 95 * 1024 * 1024:
    sys.exit(f"file too large for upload: {size} bytes")
info.update(out=os.path.relpath(out, ROOT), video_seconds=round(vdur, 1), bytes=size, seconds=round(time.time() - t, 1), page_msg=msg)
print(json.dumps(info, ensure_ascii=False))
