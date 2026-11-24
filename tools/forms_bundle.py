"""חבילת טפסי החתמת הציוד החתומים כקובץ PDF אחד (יקיר 24.11.2026).

הטפסים נשמרים כתמונות ממוספרות בתיקייה `C:/Users/walla/ppe-tracker/signed_forms_bundle/` (NN_<שם>.jpg|png-כ-jpg).
  --seed <pdf>            : פעם אחת — מחלץ את התמונות (JPEG) מ-PDF קודם לתיקייה, לפי סדר העמודים.
  --add <תמונה> --name X  : מוסיף טופס חתום חדש (או מחליף טופס קיים עם אותו --name) בסוף החבילה.
  --build <pdf>           : בונה את ה-PDF (עמוד לכל טופס, ללא שינוי באיכות). קובץ להצמדה בטיוטה: agent/home/draft_files/.
  --list                  : מציג את החבילה ומזהיר על טופס בלי שם (חובה שם לכל טופס; נרשם ב-names.json בתיקייה).
  --rename NN "שם"        : נותן/מתקן שם לטופס מס' NN (שם הקובץ + names.json). --note "..." מוסיף הערה (למשל "קריאת כתב יד לא ודאית").
  --stamp NN              : מוסיף את חתימת האחראי הלוגיסטי (יקיר) לטופס דיגיטלי שחסרה בו ("ממתין לחתימה"), על העותק בחבילה בלבד,
                            עם כיתוב "נוסף בחבילה <תאריך>" (הוראת יקיר 24.11.2026). תבנית החתימה: _sig_template.png (נחתכת מטופס חתום).
  --make-sig NN           : חותך את תבנית החתימה מטופס דיגיטלי חתום מס' NN (פעם אחת).
JPEG בלבד (בלי ספריות חיצוניות). הסדר: לפי המספר בשם הקובץ.
"""
import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path

DIR = Path("C:/Users/walla/ppe-tracker/signed_forms_bundle")
SCALE = 0.48


def seed(pdf: Path) -> None:
    b = pdf.read_bytes()
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj\s*(.*?)endobj", b, re.S):
        objs[int(m.group(1))] = m.group(2)
    kids = re.search(rb"/Kids\s*\[([^\]]*)\]", b).group(1)
    page_ids = [int(x) for x in re.findall(rb"(\d+) 0 R", kids)]
    DIR.mkdir(exist_ok=True)
    n = 0
    for pid in page_ids:
        body = objs[pid]
        res = re.search(rb"/Resources\s*(\d+) 0 R", body)
        resb = objs[int(res.group(1))] if res else body
        im = re.search(rb"/XObject\s*<<[^>]*?/\w+\s+(\d+) 0 R", resb) or re.search(rb"/XObject\s*(\d+) 0 R", resb)
        iid = int(im.group(1))
        o = objs[iid]
        s = o.index(b"stream") + 6
        if o[s:s + 2] == b"\r\n":
            s += 2
        elif o[s:s + 1] == b"\n":
            s += 1
        ln = int(re.search(rb"/Length\s+(\d+)", o).group(1))
        data = o[s:s + ln]
        assert data[:2] == b"\xff\xd8", f"page obj {pid}: not a jpeg"
        n += 1
        (DIR / f"{n:02d}_seed.jpg").write_bytes(data)
    print("נחלצו", n, "טפסים אל", DIR)


def items():
    return sorted(DIR.glob("*.jpg"))


NAMES = DIR / "names.json"


def load_names():
    return json.loads(NAMES.read_text(encoding="utf-8")) if NAMES.exists() else {}


def save_names(d):
    NAMES.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def find(nn):
    for p in items():
        if p.stem.split("_")[0] == f"{int(nn):02d}":
            return p
    raise SystemExit(f"אין טופס {nn}")


def rename(nn, name, note=None):
    p = find(nn)
    safe = re.sub(r"[^\w֐-׿-]+", "_", name).strip("_")
    dst = p.with_name(f"{p.stem.split('_')[0]}_{safe}.jpg")
    if dst != p:
        p.rename(dst)
    d = load_names()
    d[f"{int(nn):02d}"] = {"name": name, "note": note or d.get(f"{int(nn):02d}", {}).get("note", "")}
    save_names(d)
    print("שם נרשם:", dst.name)


def _fz():
    try:
        import pymupdf as fz
    except ImportError:
        import fitz as fz
    return fz


SIG = DIR / "_sig_template.png"
# מיקום תיבת "חתימת האחראי הלוגיסטי" בטופס הדיגיטלי, כשבר ממדי העמוד (רוחב/גובה), נמדד על הטפסים החתומים
SIG_BOX = (0.19, 0.640, 0.35, 0.690)      # הקווים עצמם
CAP_BOX = (0.15, 0.688, 0.47, 0.705)      # שורת הכיתוב מתחתיה


def make_sig(nn):
    fz = _fz()
    pm = fz.Pixmap(str(find(nn)))
    w, h = pm.width, pm.height
    r = fz.IRect(int(SIG_BOX[0] * w), int(SIG_BOX[1] * h), int(SIG_BOX[2] * w), int(SIG_BOX[3] * h))
    pm2 = fz.Pixmap(pm.colorspace, r, pm.alpha)
    pm2.copy(pm, r)
    pm2.save(str(SIG))
    print("תבנית חתימה נשמרה:", SIG, pm2.width, "x", pm2.height)


def visual_rtl(text):
    """pymupdf לא מבצע bidi: הופך סדר מילים ואותיות עבריות, משאיר מספרים/לטינית כמות שהם."""
    out = []
    for w in text.split(" "):
        out.append(w[::-1] if re.search(r"[֐-׿]", w) else w)
    return " ".join(reversed(out))


def stamp(nn):
    import datetime
    fz = _fz()
    p = find(nn)
    bak = DIR / "_orig"
    bak.mkdir(exist_ok=True)
    if not (bak / p.name).exists():
        shutil.copyfile(p, bak / p.name)   # המקור נשמר פעם אחת, לפני החתימה
    pm = fz.Pixmap(str(bak / p.name))
    w, h = pm.width, pm.height
    doc = fz.open()
    page = doc.new_page(width=w, height=h)
    page.insert_image(page.rect, filename=str(bak / p.name))
    box = fz.Rect(SIG_BOX[0] * w, SIG_BOX[1] * h, SIG_BOX[2] * w, SIG_BOX[3] * h)
    page.insert_image(box, filename=str(SIG))
    cap = fz.Rect(CAP_BOX[0] * w, CAP_BOX[1] * h, CAP_BOX[2] * w, CAP_BOX[3] * h)
    page.draw_rect(cap, color=None, fill=(1, 1, 1))
    txt = visual_rtl(f"יקיר בוחבוט · {datetime.date.today():%d/%m/%Y} · נוסף בחבילה")
    page.insert_font(fontname="heb", fontfile="C:/Windows/Fonts/arial.ttf")
    page.insert_textbox(cap, txt, fontname="heb", fontsize=h * 0.0085, color=(0.35, 0.4, 0.5), align=1)
    out = page.get_pixmap(matrix=fz.Matrix(1, 1))
    out.save(str(p), jpg_quality=95)
    print("נוספה חתימת האחראי הלוגיסטי:", p.name)


def add(img: Path, name: str) -> None:
    DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^\w\u0590-\u05ff-]+", "_", name)
    old = [p for p in items() if p.stem.split("_", 1)[1:] == [safe]]
    if old:
        dst = old[0]
    else:
        nxt = max([int(p.stem.split("_")[0]) for p in items()] + [0]) + 1
        dst = DIR / f"{nxt:02d}_{safe}.jpg"
        d = load_names()
        d[f"{nxt:02d}"] = {"name": name, "note": ""}
        save_names(d)
    if img.suffix.lower() not in (".jpg", ".jpeg"):
        raise SystemExit("רק JPEG")
    shutil.copyfile(img, dst)
    print("נשמר:", dst.name)


def jpeg_size(data: bytes):
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        mk = data[i + 1]
        if 0xC0 <= mk <= 0xCF and mk not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    raise ValueError("no size")


def build(out: Path) -> None:
    files = items()
    nameless = [f.name for f in files if f.stem.endswith("_seed")]
    if nameless:
        print("אזהרה: טפסים בלי שם:", len(nameless), "- לתת שם עם --rename לפני שליחה")
    objs = []  # bytes per object, 1-based

    def new(b):
        objs.append(b)
        return len(objs)
    cat = new(b"")  # 1
    pages = new(b"")  # 2
    kids = []
    for f in files:
        d = f.read_bytes()
        w, h = jpeg_size(d)
        im = new(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /Filter /DCTDecode /BitsPerComponent 8 /ColorSpace /DeviceRGB /Length %d >>\nstream\n" % (w, h, len(d)) + d + b"\nendstream")
        pw, ph = round(w * SCALE, 2), round(h * SCALE, 2)
        cs = b"q %s 0 0 %s 0 0 cm /Im0 Do Q" % (str(pw).encode(), str(ph).encode())
        c = new(b"<< /Length %d >>\nstream\n" % len(cs) + cs + b"\nendstream")
        p = new(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %s %s] /Resources << /XObject << /Im0 %d 0 R >> >> /Contents %d 0 R >>" % (pages, str(pw).encode(), str(ph).encode(), im, c))
        kids.append(p)
    objs[cat - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages
    objs[pages - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    out_b = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out_b))
        out_b += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out_b)
    out_b += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out_b += b"%010d 00000 n \n" % o
    out_b += b"trailer\n<< /Root %d 0 R /Size %d >>\nstartxref\n%d\n%%%%EOF" % (cat, len(objs) + 1, x)
    out.write_bytes(bytes(out_b))
    print("נבנה:", out, len(files), "עמודים,", round(len(out_b) / 1e6, 2), "MB")


def sync_peer():
    """מראה את תיקיית החבילה ללפטופ (ssh 4-MINE), כדי שבשני המחשבים יהיה אותו מידע (יקיר 24.11.2026). נכשל = אזהרה, לא עוצר."""
    import subprocess
    d = "C:/Users/walla/ppe-tracker/signed_forms_bundle"
    try:
        subprocess.run(["ssh", "-o", "ConnectTimeout=10", "4-MINE", f'cmd /c if not exist "{d}" mkdir "{d}"'], capture_output=True, timeout=40)
        r = subprocess.run(["scp", "-q", "-r", str(DIR) + "/.", f"4-MINE:{d}/"], capture_output=True, text=True, timeout=300)
        print("סנכרון ללפטופ:", "הצליח" if r.returncode == 0 else "נכשל: " + r.stderr.strip()[:200])
    except Exception as e:
        print("סנכרון ללפטופ נכשל:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed")
    ap.add_argument("--add")
    ap.add_argument("--name")
    ap.add_argument("--build")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--sync", action="store_true", help="מראה את החבילה ללפטופ")
    ap.add_argument("--rename", nargs=2, metavar=("NN", "שם"))
    ap.add_argument("--note")
    ap.add_argument("--stamp", metavar="NN")
    ap.add_argument("--make-sig", metavar="NN")
    a = ap.parse_args()
    if a.seed:
        seed(Path(a.seed))
    if a.add:
        add(Path(a.add), a.name or Path(a.add).stem)
    if a.build:
        build(Path(a.build))
    if a.rename:
        rename(a.rename[0], a.rename[1], a.note)
    if a.make_sig:
        make_sig(a.make_sig)
    if a.stamp:
        stamp(a.stamp)
    if a.sync or a.rename or a.stamp or a.add or a.make_sig:
        sync_peer()
    if a.list:
        for p in items():
            nm = p.stem.split("_", 1)[1] if "_" in p.stem else ""
            print(p.name, "  <-- אין שם! --rename" if nm == "seed" else "")


if __name__ == "__main__":
    sys.exit(main())
