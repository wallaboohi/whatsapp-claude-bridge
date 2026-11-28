"""tools/invoice_index.py (owner 28.11: contextual access to invoices, OCR) — field parsing on the real cases of 28.11."""
import importlib.util
import os

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("invoice_index", os.path.join(HERE, "tools", "invoice_index.py"))
I = importlib.util.module_from_spec(spec)
spec.loader.exec_module(I)


def test_money_beats_an_account_key_next_to_total():
    t = 'כרטסת\nסה"כ מפתח חשבון710702ש י א אביטל\n68,133.00   חובה'
    assert I.parse(t)["total"] == 68133.0, "710702 is the ledger's account key, not an amount"


def test_hebrew_receipt_total_and_shekels():
    f = I.parse(': סה"כ12,284.00 / 0.00 ניכוי\nמטבע: ש"ח\nתאריך26/04/2026')
    assert f["total"] == 12284.0 and f["currency"] == "ILS" and f["doc_date"] == "2026-04-26"


def test_english_invoice_amount_due_number_and_date():
    f = I.parse("Invoice\nInvoice number LFXVYBWD-0001\nDate of issue\nOctober 10, 2026\nTotal\n₪59.00\nAmount due\n₪59.00")
    assert f["total"] == 59.0 and f["currency"] == "ILS" and f["number"] == "LFXVYBWD-0001" and f["doc_date"] == "2026-10-10"


def test_details_is_not_shekels_and_a_year_is_not_an_amount():
    f = I.parse("Billing details\nTotal 2026\nTotal USD 40.00")
    assert f["currency"] == "USD" and f["total"] == 40.0


def test_search_finds_by_any_word_and_summary_by_document_month(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "DB", str(tmp_path / "inv.db"))
    c = I.db()
    for p, vendor, date, total, body in (("a.pdf", "Anthropic, PBC", "2026-10-10", 59.0, "Claude Pro"), ("b.pdf", "מושב ארגמן", "2026-04-26", 12284.0, "קבלה מים")):
        c.execute("INSERT INTO invoices (path, account, month, vendor, doc_date, total, currency, body) VALUES (?,?,?,?,?,?,?,?)",
                  (p, "personal", "2026-05", vendor, date, total, "ILS", body))
        c.execute("INSERT INTO inv_fts (path, vendor, subject, body) VALUES (?,?,?,?)", (p, vendor, "", body))
    c.commit()
    assert "Anthropic" in I._fts_query("Anthropic OR Claude") and " OR " in I._fts_query("קבלה ארגמן")
    hits = c.execute("SELECT path FROM inv_fts WHERE inv_fts MATCH ?", (I._fts_query("ארגמן חשמל"),)).fetchall()
    assert hits == [("b.pdf",)], "any of the words, not all"


def test_an_invoice_and_its_receipt_are_one_payment(tmp_path, monkeypatch):
    """Owner 28.11: Anthropic's monthly mail holds the invoice AND the receipt of the same ₪59 — it is one payment, not ₪118."""
    monkeypatch.setattr(I, "DB", str(tmp_path / "inv.db"))
    c = I.db()
    for p, num, mid in (("Invoice-0002.pdf", "LFXVYBWD-0002", "m1"), ("Receipt-2468.pdf", "LFXVYBWD-0002", "m1"),
                        ("Invoice-0001.pdf", "LFXVYBWD-0001", "m0")):
        d = "2026-11-10" if "0002" in p or "2468" in p else "2026-10-10"
        c.execute("INSERT INTO invoices (path, account, vendor, doc_date, number, total, currency, mail_id) VALUES (?,?,?,?,?,?,?,?)",
                  (p, "personal", "Anthropic, PBC", d, num, 59.0, "ILS", mid))
    c.commit()
    import io, contextlib, json as _j
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        I.summary(month="2026-11")
    rows = [_j.loads(l) for l in buf.getvalue().splitlines()]
    assert rows == [{"account": "personal", "vendor": "Anthropic, PBC", "month": "2026-11", "currency": "ILS", "count": 1, "total": 59.0}]


def test_every_payment_has_its_source_and_an_uncertain_reading_is_flagged(tmp_path, monkeypatch):
    """Owner 28.11: "איך נדאג שלא תתבלבל?" — a total always comes with the payments behind it and the reasons to check them."""
    assert I.parse("טלראן תקשורת 511133142 :.רמלה ח.פ מקור 264487356 :ת.ז./ח.פ")["number"] == "264487356", "Telran's number"
    monkeypatch.setattr(I, "DB", str(tmp_path / "inv.db"))
    c = I.db()
    c.execute("INSERT INTO invoices (path, account, vendor, doc_date, number, total, currency, method, mail_id) VALUES "
              "('a.pdf','personal','Anthropic, PBC','2026-11-10','LFXVYBWD-0002',59,'ILS','text','m1'),"
              "('b.pdf','personal','Anthropic, PBC','2026-11-10','LFXVYBWD-0002',59,'ILS','text','m1'),"
              "('c.jpg','personal','מוסך','2026-11-12',NULL,300,'','ocr','m2')")
    c.commit()
    import io, contextlib, json as _j
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        I.payments(month="2026-11")
    rows = {r["vendor"]: r for r in (_j.loads(l) for l in buf.getvalue().splitlines())}
    assert rows["Anthropic, PBC"]["certain"] and sorted(rows["Anthropic, PBC"]["files"]) == ["a.pdf", "b.pdf"]
    assert not rows["מוסך"]["certain"] and set(rows["מוסך"]["why"]) == {"נקרא ב-OCR", "אין מספר חשבונית", "מטבע לא זוהה"}
