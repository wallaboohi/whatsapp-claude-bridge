"""חבילת טפסי החתמת הציוד החתומים כקובץ PDF אחד (יקיר 24.11.2026).

הטפסים נשמרים כתמונות ממוספרות בתיקייה `C:/Users/walla/ppe-tracker/signed_forms_bundle/` (NN_<שם>.jpg|png-כ-jpg).
  --seed <pdf>            : פעם אחת — מחלץ את התמונות (JPEG) מ-PDF קודם לתיקייה, לפי סדר העמודים.
  --add <תמונה> --name X  : מוסיף טופס חתום חדש (או מחליף טופס קיים עם אותו --name) בסוף החבילה.
  --build <pdf>           : בונה את ה-PDF (עמוד לכל טופס, ללא שינוי באיכות). קובץ להצמדה בטיוטה: agent/home/draft_files/.
  --list                  : מציג את החבילה.
JPEG בלבד (בלי ספריות חיצוניות). הסדר: לפי המספר בשם הקובץ.
"""
import argparse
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


def add(img: Path, name: str) -> None:
    DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^\w\u0590-\u05ff-]+", "_", name)
    old = [p for p in items() if p.stem.split("_", 1)[1:] == [safe]]
    if old:
        dst = old[0]
    else:
        nxt = max([int(p.stem.split("_")[0]) for p in items()] + [0]) + 1
        dst = DIR / f"{nxt:02d}_{safe}.jpg"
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed")
    ap.add_argument("--add")
    ap.add_argument("--name")
    ap.add_argument("--build")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.seed:
        seed(Path(a.seed))
    if a.add:
        add(Path(a.add), a.name or Path(a.add).stem)
    if a.build:
        build(Path(a.build))
    if a.list:
        for p in items():
            print(p.name)


if __name__ == "__main__":
    sys.exit(main())
