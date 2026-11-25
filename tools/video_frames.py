"""פריימים מקובץ וידאו מקומי (mp4/H.264) דרך Chrome, בלי ffmpeg.
שימוש: uv run -q --no-project python -I -X utf8 tools/video_frames.py <video.mp4> <outdir> [כל_כמה_שניות=6]"""
import sys, pathlib
from playwright.sync_api import sync_playwright
v = pathlib.Path(sys.argv[1]).resolve(); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
step = float(sys.argv[3]) if len(sys.argv) > 3 else 6
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    pg = b.new_page(viewport={'width': 1280, 'height': 720})
    pg.goto(v.as_uri())
    pg.wait_for_function('document.querySelector("video") && document.querySelector("video").readyState>=2')
    dur = pg.evaluate('document.querySelector("video").duration')
    t, i = 1.0, 0
    while t < dur:
        pg.evaluate('t=>new Promise(r=>{const v=document.querySelector("video");v.pause();v.onseeked=()=>r();v.currentTime=t})', t)
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(out / f'f{i:02d}_{int(t):03d}s.png')); t += step; i += 1
    b.close()
print('frames', i, 'dur', dur)
