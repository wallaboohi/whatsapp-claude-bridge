"""צפייה באתר דרך Chrome של המחשב (headless): צילום מסך מלא + טקסט + כותרות.
שימוש: uv run -q --no-project python -I -X utf8 tools/web_view.py <url> <outdir> [--wait שניות] [--full]
כותב: shot.png, text.txt. נתיב מלא ל-outdir."""
import sys, pathlib
from playwright.sync_api import sync_playwright

def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    url, out = a[0], pathlib.Path(a[1]); out.mkdir(parents=True, exist_ok=True)
    wait = float(a[a.index('--wait') + 1]) if '--wait' in a else 4
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', headless=True)
        pg = b.new_page(viewport={'width': 1280, 'height': 900})
        pg.goto(url, wait_until='domcontentloaded', timeout=60000)
        pg.wait_for_timeout(int(wait * 1000))
        pg.screenshot(path=str(out / 'shot.png'), full_page='--full' in a)
        (out / 'text.txt').write_text(pg.inner_text('body'), encoding='utf8')
        print(pg.title(), '->', out)
        b.close()
main()
