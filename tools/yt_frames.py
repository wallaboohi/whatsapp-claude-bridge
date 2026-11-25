"""צילומי מסך מסרטון יוטיוב דרך Chrome (headless) בפרקי זמן קבועים, כדי לראות עיצוב ממשק.
שימוש: uv run -q --no-project python -I -X utf8 tools/yt_frames.py <video_id> <outdir> [כל_כמה_שניות=10] [כמה=10]"""
import sys, pathlib
from playwright.sync_api import sync_playwright
vid, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
step = int(sys.argv[3]) if len(sys.argv) > 3 else 10
n = int(sys.argv[4]) if len(sys.argv) > 4 else 10
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required', '--mute-audio'])
    pg = b.new_page(viewport={'width': 1280, 'height': 720})
    pg.goto(f'https://www.youtube.com/watch?v={vid}', wait_until='domcontentloaded')
    pg.wait_for_timeout(5000)
    for i in range(n):
        pg.screenshot(path=str(out / f'f{i:02d}.png'))
        pg.wait_for_timeout(step * 1000)
    b.close()
print('done', vid)
