"""Invoice index (owner 28.11: "וודא שיש גישה הקשרית לחשבוניות ויש לך OCR ברמה מספיק גבוהה ... שהגשר ידע לגשת לפי הקשר").

Every file in the invoice folder (gmail.py invoices saves them: <mail_invoice_dir>/<mailbox>/<YYYY-MM>/<date>_<sender>_<file>) is read once:
  - PDF with a text layer -> its text (PyMuPDF); a scanned PDF / an image -> OCR (Tesseract heb+eng at 300 dpi, page by page);
  - the mail around it (_mail_index.jsonl: sender, subject, mailbox, date) is joined to it;
  - fields are parsed in code: vendor, document date, number, total, VAT, currency.
Stored in agent/invoices.db (local only): table invoices + a full-text index (inv_fts) over vendor, subject and the whole text,
so the bridge answers by meaning ("כמה שילמתי לאנתרופיק בנובמבר", "החשבונית של מכללת מישלב"), not only by file name.

    python tools/pyenv.py run tools/invoice_index.py build [--force]        new / changed files only (--force: all again)
    python tools/pyenv.py run tools/invoice_index.py search "<words>" [N]   JSON lines: vendor, date, total, file, mailbox, a snippet
    python tools/pyenv.py run tools/invoice_index.py summary [--vendor X] [--month YYYY-MM] [--account work]   totals per vendor and month
    python tools/pyenv.py run tools/invoice_index.py payments [--month YYYY-MM] [--vendor X]   every payment with its source + certain or not
    python tools/pyenv.py run tools/invoice_index.py show <file>            everything stored about one file, with its full text
    python tools/pyenv.py run tools/invoice_index.py stats
"""
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "agent", "invoices.db")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TEXT_EXT = (".pdf",)
IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp")


def folder():
    try:
        cfg = json.load(open(os.path.join(ROOT, "agent", "config.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return cfg.get("mail_invoice_dir") or os.path.join(os.path.expanduser("~"), "Documents", "חשבוניות")


def db():
    c = sqlite3.connect(DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS invoices (path TEXT PRIMARY KEY, account TEXT, month TEXT, mail_from TEXT, subject TEXT, vendor TEXT, "
              "doc_date TEXT, number TEXT, total REAL, vat REAL, currency TEXT, method TEXT, chars INTEGER, mtime REAL, indexed TEXT, body TEXT)")
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS inv_fts USING fts5(path UNINDEXED, vendor, subject, body, tokenize='unicode61')")
    if "mail_id" not in [r[1] for r in c.execute("PRAGMA table_info(invoices)")]:
        c.execute("ALTER TABLE invoices ADD COLUMN mail_id TEXT")  # owner 28.11: the files of one mail are one payment
    return c


# owner 28.11 ("איך הגעת לתשלומים לאנתרופיק?"): Anthropic sends ONE mail per month with TWO files — the invoice and the receipt of the
# same payment — and the summary counted ₪59 twice (₪118). One payment = one invoice number (or, without one, one mail) and one total.
PAYMENT_KEY = "vendor, total, COALESCE(NULLIF(number, ''), NULLIF(mail_id, ''), path)"


# ---------- reading ----------

def tesseract():
    exe = shutil.which("tesseract") or os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tesseract-OCR", "tesseract.exe")
    if not os.path.exists(exe):
        return None, None
    for d in (os.environ.get("WA_TESSDATA"), os.path.join(os.path.expanduser("~"), "tools", "tessdata"), os.path.join(os.path.dirname(exe), "tessdata")):
        if d and os.path.exists(os.path.join(d, "heb.traineddata")):
            return exe, d
    return exe, None


def ocr_image(path):
    exe, data = tesseract()
    if not exe:
        return ""
    cmd = [exe, path, "stdout", "-l", "heb+eng" if data else "eng", "--psm", "6"] + (["--tessdata-dir", data] if data else [])
    r = subprocess.run(cmd, capture_output=True, timeout=180, creationflags=NO_WINDOW)
    return r.stdout.decode("utf-8", "replace")


def read_file(path):
    """(text, method). A PDF page with almost no text layer is rendered at 300 dpi and OCR'd."""
    low = path.lower()
    if low.endswith(IMG_EXT):
        return ocr_image(path), "ocr"
    if not low.endswith(TEXT_EXT):
        return "", "none"
    import pymupdf
    out, method = [], "text"
    with pymupdf.open(path) as doc:
        for i, page in enumerate(doc):
            if i >= 6:
                break
            t = page.get_text() or ""
            if len(t.strip()) < 40:
                with tempfile.TemporaryDirectory() as tmp:
                    png = os.path.join(tmp, "p.png")
                    page.get_pixmap(dpi=300).save(png)
                    t = ocr_image(png)
                method = "ocr" if method == "text" and i == 0 else ("mixed" if method != "ocr" else "ocr")
            out.append(t)
    return "\n".join(out), method


# ---------- fields ----------

NUM = r"-?\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|-?\d+(?:\.\d{1,2})?"
TOTAL_KEYS = ['סה"כ לתשלום', "סה״כ לתשלום", "סך הכל לתשלום", "לתשלום", 'סה"כ כולל מע"מ', "סה״כ כולל מע״מ", 'סה"כ', "סה״כ", "סך הכל",
              "amount due", "total due", "grand total", "amount paid", "total"]
VAT_KEYS = ['מע"מ', "מע״מ", "vat", "tax"]


def _nums(s):
    out = []
    for n in re.findall(NUM, s):
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        if 0 < abs(v) < 10_000_000 and not (1900 <= v <= 2100 and "." not in n):  # a year is not an amount
            out.append(v)
    return out


def _money(s):
    """Amounts written as money (with agorot/cents: 1,284.00 / 59.00) — a key, an account or a document number never has them."""
    return [float(n.replace(",", "")) for n in re.findall(r"-?\d{1,3}(?:,\d{3})*\.\d{2}(?!\d)|-?\d+\.\d{2}(?!\d)", s)]


def _line_with(text, keys):
    """The value on the first line that has one of the keys (in key order); Hebrew text layers are often reversed, so both ways.
    Money (x.xx) on that line or the next wins; a plain integer only when no money is near (live 28.11: a ledger's account key 710702
    sat right after 'סה"כ')."""
    lines = [l for l in text.splitlines() if l.strip()]
    for k in keys:
        for i, l in enumerate(lines):
            for cand in (l, l[::-1]):
                if k in cand.lower():
                    after = cand.lower().split(k, 1)[1]
                    nxt = lines[i + 1] if i + 1 < len(lines) else ""
                    vals = _money(after) or _money(cand) or _money(nxt)
                    if not vals:
                        vals = [v for v in (_nums(after) or _nums(cand)) if v < 100000 or "." in str(v)]
                    vals = [abs(v) for v in vals if v]
                    if vals:
                        return max(vals) if k not in VAT_KEYS else vals[-1]
    return None


def parse(text, mail_date=""):
    low = text.lower()
    cur = ("ILS" if re.search(r"₪|ש\"ח|ש״ח|\bnis\b|\bils\b|שקל|מטבע\s*:?\s*ש", low) else "USD" if re.search(r"\$|\busd\b", low)
           else "EUR" if re.search(r"€|\beur\b", low) else "")  # word bounds: "details" is not ILS
    num = None
    for m in re.finditer(r"(?:חשבונית(?:\s+מס)?(?:\s+קבלה)?|קבלה|invoice|receipt)\s*(?:מס['׳]?|no\.?|number|#)?\s*[:#]?\s*([A-Z0-9\-/]*\d[A-Z0-9\-/]*)",
                         text, re.I):
        if len(m.group(1)) >= 3:  # a number has digits ("Invoice\nInvoice number X": not the word "Invoice")
            num = m.group(1)
            break
    if not num:  # Israeli invoices (live 28.11, Telran): the number sits next to "מקור" / "מספר הקצאה" in a reversed text layer
        m = re.search(r"(?:מקור|מספר חשבונית|חשבונית מס מספר)\s*:?\s*(\d{6,})", text)
        num = m.group(1) if m else None
    date = None
    # (?<!\d) and not \b: Hebrew glues words to digits ("תאריך26/04/2026")
    for pat, fmt in ((r"(?<!\d)(\d{1,2})[/.](\d{1,2})[/.](20\d{2})(?!\d)", "dmy"), (r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)", "ymd")):
        d = re.search(pat, text)
        if d:
            try:
                y, mo, da = (int(d[3]), int(d[2]), int(d[1])) if fmt == "dmy" else (int(d[1]), int(d[2]), int(d[3]))
                date = dt.date(y, mo, da).isoformat()
                break
            except ValueError:
                pass
    if not date:
        m2 = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d{2})", low)
        if m2:
            try:
                date = dt.datetime.strptime(f"{m2[1]} {m2[2]} {m2[3]}", "%b %d %Y").date().isoformat()
            except ValueError:
                pass
    return {"total": _line_with(text, TOTAL_KEYS), "vat": _line_with(text, VAT_KEYS), "currency": cur, "number": num,
            "doc_date": date or (mail_date or "")[:10]}


def vendor_of(mail_from, path):
    if mail_from:
        import email.utils
        name, addr = email.utils.parseaddr(mail_from)
        return (name or addr).strip('"')
    parts = os.path.basename(path).split("_")
    return parts[1] if len(parts) > 2 else ""


# ---------- commands ----------

def mail_meta(root):
    meta = {}
    for dirpath, _, files in os.walk(root):
        if "_mail_index.jsonl" in files:
            for line in open(os.path.join(dirpath, "_mail_index.jsonl"), encoding="utf-8"):
                try:
                    r = json.loads(line)
                    meta[os.path.normcase(os.path.abspath(r["file"]))] = r
                except (ValueError, KeyError):
                    continue
    return meta


def build(force=False):
    root = folder()
    if not os.path.isdir(root):
        print(json.dumps({"indexed": 0, "folder": root, "note": "no invoice folder yet"}, ensure_ascii=False))
        return
    meta, c, n, ocr = mail_meta(root), db(), 0, 0
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn.startswith("_") or not fn.lower().endswith(TEXT_EXT + IMG_EXT):
                continue
            p = os.path.abspath(os.path.join(dirpath, fn))
            mt = os.path.getmtime(p)
            old = c.execute("SELECT mtime FROM invoices WHERE path = ?", (p,)).fetchone()
            if old and old[0] == mt and not force:
                continue
            try:
                text, method = read_file(p)
            except Exception as e:
                text, method = "", f"error: {str(e)[:60]}"
            rel = os.path.relpath(p, root).split(os.sep)
            mm = meta.get(os.path.normcase(p), {})
            f = parse(text, mm.get("date") or "")
            vendor = vendor_of(mm.get("from", ""), p)
            row = (p, mm.get("account") or (rel[0] if len(rel) > 2 else ""), rel[-2] if len(rel) > 1 else "", mm.get("from", ""), mm.get("subject", ""),
                   vendor, f["doc_date"], f["number"], f["total"], f["vat"], f["currency"], method, len(text), mt,
                   dt.datetime.now().isoformat(timespec="seconds"), text[:60000], mm.get("id") or "")
            c.execute("INSERT OR REPLACE INTO invoices (path, account, month, mail_from, subject, vendor, doc_date, number, total, vat, currency, "
                      "method, chars, mtime, indexed, body, mail_id) VALUES (" + ",".join("?" * len(row)) + ")", row)
            c.execute("DELETE FROM inv_fts WHERE path = ?", (p,))
            c.execute("INSERT INTO inv_fts (path, vendor, subject, body) VALUES (?,?,?,?)", (p, vendor, mm.get("subject", ""), text[:60000]))
            n += 1
            ocr += method in ("ocr", "mixed")
    c.commit()
    total = c.execute("SELECT count(*) FROM invoices").fetchone()[0]
    print(json.dumps({"indexed": n, "ocr": ocr, "in_index": total, "folder": root}, ensure_ascii=False))


def _fts_query(q):
    """Any of the words (prefix), best match first (bm25) — a question by meaning names a few words, not all of them in one file."""
    words = [w for w in re.findall(r"[\w\"״'׳.@-]+", q) if len(w) > 1 and w.upper() not in ("OR", "AND", "NOT")]
    return " OR ".join('"' + w.replace('"', "") + '"*' for w in words)


def search(q, limit=15):
    c = db()
    fq = _fts_query(q)
    rows = []
    if fq:
        rows = c.execute("SELECT i.path, i.account, i.vendor, i.doc_date, i.total, i.currency, i.number, i.subject, "
                         "snippet(inv_fts, 3, '[', ']', ' … ', 12) FROM inv_fts JOIN invoices i ON i.path = inv_fts.path "
                         "WHERE inv_fts MATCH ? ORDER BY bm25(inv_fts), i.doc_date DESC LIMIT ?", (fq, limit)).fetchall()
    for r in rows:
        print(json.dumps({"file": r[0], "account": r[1], "vendor": r[2], "date": r[3], "total": r[4], "currency": r[5], "number": r[6],
                          "subject": r[7], "snippet": r[8]}, ensure_ascii=False))
    if not rows:
        print(json.dumps({"found": 0, "query": q}, ensure_ascii=False))


def summary(vendor="", month="", account=""):
    c = db()
    where, args = ["total IS NOT NULL"], []
    if vendor:
        where.append("(vendor LIKE ? OR mail_from LIKE ? OR subject LIKE ?)")
        args += [f"%{vendor}%"] * 3
    if month:
        where.append("COALESCE(NULLIF(substr(doc_date,1,7),''), month) = ?")
        args.append(month)
    if account:
        where.append("account = ?")
        args.append(account)
    payments = (f"SELECT account, vendor, min(doc_date) doc_date, currency, total FROM invoices WHERE {' AND '.join(where)} "
                f"GROUP BY {PAYMENT_KEY}")
    for r in c.execute(f"SELECT account, vendor, substr(doc_date,1,7) m, currency, count(*), round(sum(total),2) FROM ({payments}) "
                       f"GROUP BY account, vendor, m, currency ORDER BY m DESC, 6 DESC", args):
        print(json.dumps({"account": r[0], "vendor": r[1], "month": r[2], "currency": r[3], "count": r[4], "total": r[5]}, ensure_ascii=False))


def payments(month="", vendor=""):
    """Owner 28.11 ("איך נדאג שלא תתבלבל?"): every payment behind a total, with its source — date, invoice number, the files (an invoice +
    its receipt are one payment) — and whether the reading is certain: a text layer + a number + a currency + a total = certain;
    an OCR reading or a missing field = "uncertain" with the reason. Nothing is summed without this list."""
    c = db()
    where, args = ["total IS NOT NULL"], []
    if month:
        where.append("COALESCE(NULLIF(substr(doc_date,1,7),''), month) = ?")
        args.append(month)
    if vendor:
        where.append("(vendor LIKE ? OR mail_from LIKE ? OR subject LIKE ?)")
        args += [f"%{vendor}%"] * 3
    rows = c.execute(f"SELECT account, vendor, min(doc_date), currency, total, max(number), group_concat(path, '|'), group_concat(method, '|') "
                     f"FROM invoices WHERE {' AND '.join(where)} GROUP BY {PAYMENT_KEY} ORDER BY 3", args).fetchall()
    for acc, ven, d, cur, total, num, paths, methods in rows:
        why = []
        if "ocr" in (methods or "") or "mixed" in (methods or ""):
            why.append("נקרא ב-OCR")
        if not num:
            why.append("אין מספר חשבונית")
        if not cur:
            why.append("מטבע לא זוהה")
        files = [os.path.basename(p) for p in (paths or "").split("|") if p]
        print(json.dumps({"account": acc, "vendor": ven, "date": d, "total": total, "currency": cur or "", "number": num or "",
                          "files": files, "certain": not why, "why": why}, ensure_ascii=False))


def show(path):
    c = db()
    r = c.execute("SELECT * FROM invoices WHERE path = ? OR path LIKE ?", (path, f"%{path}%")).fetchone()
    if not r:
        sys.exit("not in the index")
    cols = [d[1] for d in c.execute("PRAGMA table_info(invoices)")]
    print(json.dumps(dict(zip(cols, r)), ensure_ascii=False, indent=1))


def stats():
    c = db()
    r = c.execute("SELECT count(*), sum(method IN ('ocr','mixed')), sum(total IS NOT NULL), sum(chars < 40), min(NULLIF(doc_date,'')), max(NULLIF(doc_date,'')) "
                  "FROM invoices").fetchone()
    print(json.dumps({"files": r[0], "ocr": r[1], "with_total": r[2], "no_text": r[3], "from": r[4], "to": r[5], "folder": folder(),
                      "tesseract": bool(tesseract()[0]), "hebrew": bool(tesseract()[1])}, ensure_ascii=False))


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    if a[0] == "build":
        return build("--force" in a)
    if a[0] == "search":
        return search(a[1], int(a[2]) if len(a) > 2 else 15)
    if a[0] == "summary":
        opt = {k: a[a.index(k) + 1] for k in ("--vendor", "--month", "--account") if k in a and a.index(k) + 1 < len(a)}
        return summary(opt.get("--vendor", ""), opt.get("--month", ""), opt.get("--account", ""))
    if a[0] == "payments":
        opt = {k: a[a.index(k) + 1] for k in ("--vendor", "--month") if k in a and a.index(k) + 1 < len(a)}
        return payments(opt.get("--month", ""), opt.get("--vendor", ""))
    if a[0] == "show":
        return show(a[1])
    if a[0] == "stats":
        return stats()
    sys.exit(f"unknown command {a[0]}")


if __name__ == "__main__":
    main()
