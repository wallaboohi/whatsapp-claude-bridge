"""Kiosk ledger ("סינוס שומר הקופה"): a small prepaid-account calculator, all in code (owner 28.11).

A parent leaves a prepaid balance at the school kiosk; the child takes items, the seller deducts. The balance may go negative.
The ledger keeps prices and every entry, so the child always sees the cost from the bridge's own numbers, not only the seller's.
The AI never calculates: it only turns the child's words into one of the commands below, and prints what the command returns.

  python tools/kiosk_ledger.py status                        current balance, last entries, items waiting for a price
  python tools/kiosk_ledger.py buy "שוקו*2" "במבה" [--date YYYY-MM-DD]   items taken (name[*qty][=price]); price from the price list
  python tools/kiosk_ledger.py deposit 100 ["note"]           money added to the account at the kiosk
  python tools/kiosk_ledger.py price set "שוקו" 7             set / change a price (also resolves entries that waited for it)
  python tools/kiosk_ledger.py price list | price del "שוקו"
  python tools/kiosk_ledger.py void <id|last>                 cancel an entry (kept, marked cancelled; never deleted)
  python tools/kiosk_ledger.py set-balance 120 ["note"]       the owner states the real balance: only a PROPOSAL; set-balance --confirm applies it after the owner says yes
  python tools/kiosk_ledger.py kiosk-balance 83.5             the balance the seller says: compared with ours (cross-check)
  python tools/kiosk_ledger.py report [days]                  usage by item and by day
  python tools/kiosk_ledger.py daily                          the morning summary text (used by the bridge at 07:50 Sun-Thu)

Money is stored in agorot (integers). Data: KIOSK_DB or C:/ClaudeGuests/rif/kiosk.db. Nothing is ever deleted.
"""
import datetime as dt
import os
import re
import sqlite3
import sys

DB = os.environ.get("KIOSK_DB") or "C:/ClaudeGuests/rif/kiosk.db"


def con():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS prices(name TEXT PRIMARY KEY, ag INTEGER NOT NULL, updated TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, day TEXT NOT NULL,
        kind TEXT NOT NULL, item TEXT, qty INTEGER, unit_ag INTEGER, amount_ag INTEGER, note TEXT, voided INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS seller_checks(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, seller_ag INTEGER, ours_ag INTEGER);
    """)
    return db


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").replace('"', "").replace("'", "").replace("״", "").replace("׳", "")).strip()


def to_ag(x):
    s = str(x).replace("₪", "").replace("ש\"ח", "").replace(",", ".").strip()
    try:
        return int(round(float(s) * 100))
    except ValueError:
        raise SystemExit(f"סכום לא תקין: {x!r}")


def shek(ag, sign=False):
    if ag is None:
        return "?"
    v = abs(ag) / 100
    t = f"{v:.2f}".rstrip("0").rstrip(".") if abs(ag) % 100 else f"{abs(ag) // 100}"
    pre = ("-" if ag < 0 else "+" if sign and ag > 0 else "")
    return f"{pre}{t} ₪"


def balance(db):
    return db.execute("SELECT coalesce(sum(amount_ag),0) FROM entries WHERE voided=0 AND amount_ag IS NOT NULL").fetchone()[0]


def pending(db):
    return db.execute("SELECT id, item, qty, day FROM entries WHERE voided=0 AND kind='buy' AND amount_ag IS NULL ORDER BY id").fetchall()


def find_price(db, name):
    """(ag, matched_name) | (None, [candidates]); exact first, then a unique containing match; never a guess between several."""
    n = norm(name)
    r = db.execute("SELECT ag, name FROM prices WHERE name=?", (n,)).fetchone()
    if r:
        return r[0], r[1]
    c = [x for x in db.execute("SELECT ag, name FROM prices") if n and (n in x[1] or x[1] in n)]
    if len(c) == 1:
        return c[0][0], c[0][1]
    return None, [x[1] for x in c]


def now():
    return dt.datetime.now()


def bal_line(db):
    b = balance(db)
    if b < 0:
        return f"היתרה: *{shek(b)}* (במינוס של {shek(-b)})"
    return f"היתרה: *{shek(b)}*"


def cmd_status(db, _a):
    out = [bal_line(db)]
    rows = db.execute("SELECT id, day, kind, item, qty, amount_ag FROM entries WHERE voided=0 ORDER BY id DESC LIMIT 6").fetchall()
    if rows:
        out.append("\nהרישומים האחרונים:")
        for i, day, kind, item, qty, amt in rows:
            what = f"{item} ×{qty}" if kind == "buy" else (item or "הפקדה")
            out.append(f"#{i} {day[8:]}/{day[5:7]} · {what} · {shek(amt, True) if amt is not None else 'ממתין למחיר'}")
    p = pending(db)
    if p:
        out.append("\nממתינים למחיר (לא נכללים ביתרה): " + ", ".join(f"{x[1]} ×{x[2]}" for x in p))
    last = db.execute("SELECT ts, seller_ag, ours_ag FROM seller_checks ORDER BY id DESC LIMIT 1").fetchone()
    if last:
        out.append(f"\nהצלבה אחרונה מול הקיוסק ({last[0][:10]}): אצלו {shek(last[1])}, אצלנו {shek(last[2])}, הפרש {shek(last[1] - last[2], True)}")
    return "\n".join(out)


def cmd_buy(db, a):
    day = now().date().isoformat()
    if "--date" in a:
        i = a.index("--date")
        day = a[i + 1]
        a = a[:i] + a[i + 2:]
    if not a:
        raise SystemExit("חסרים פריטים. דוגמה: buy \"שוקו*2\" \"במבה\"")
    lines, total, unknown = [], 0, []
    for tok in a:
        m = re.match(r"^(.*?)(?:\*(\d+))?(?:=([\d.,]+))?$", norm(tok))
        name, qty, price = norm(m.group(1)), int(m.group(2) or 1), m.group(3)
        if not name or qty < 1:
            raise SystemExit(f"פריט לא תקין: {tok!r}")
        if price is not None:
            unit, shown = to_ag(price), name
            db.execute("INSERT OR REPLACE INTO prices(name, ag, updated) VALUES (?,?,?)", (name, unit, now().isoformat(timespec="seconds")))
        else:
            unit, shown = find_price(db, name)
            if unit is None:
                if shown:
                    raise SystemExit(f"'{name}' מתאים לכמה פריטים במחירון: {', '.join(shown)}. לא ניחשתי; ציינו איזה.")
                shown = name
        amt = -unit * qty if unit is not None else None
        cur = db.execute("INSERT INTO entries(ts, day, kind, item, qty, unit_ag, amount_ag) VALUES (?,?,?,?,?,?,?)",
                         (now().isoformat(timespec="seconds"), day, "buy", shown, qty, unit, amt))
        if amt is None:
            unknown.append(shown)
            lines.append(f"#{cur.lastrowid} {name} ×{qty} · אין מחיר במחירון")
        else:
            total += -amt
            lines.append(f"#{cur.lastrowid} {shown} ×{qty} · {shek(unit)} · {shek(-amt)}")
    db.commit()
    out = ["נרשם:"] + lines + [f"\nסה\"כ בחיוב הזה: *{shek(total)}*" if total or not unknown else "", bal_line(db)]
    if unknown:
        out.append("חסר מחיר ל: " + ", ".join(unknown) + " (הרישום נשמר וייכנס ליתרה כשהמחיר יעודכן: price set \"שם\" מחיר)")
    return "\n".join(x for x in out if x != "")


def cmd_deposit(db, a):
    if not a:
        raise SystemExit("חסר סכום")
    ag = to_ag(a[0])
    if ag <= 0:
        raise SystemExit("הפקדה חייבת להיות חיובית (לתיקון: void)")
    note = " ".join(a[1:]) or None
    cur = db.execute("INSERT INTO entries(ts, day, kind, item, amount_ag, note) VALUES (?,?,?,?,?,?)",
                     (now().isoformat(timespec="seconds"), now().date().isoformat(), "deposit", "הפקדה", ag, note))
    db.commit()
    return f"נרשמה הפקדה #{cur.lastrowid}: {shek(ag, True)}\n" + bal_line(db)


def cmd_price(db, a):
    sub = a[0] if a else "list"
    if sub == "list":
        rows = db.execute("SELECT name, ag FROM prices ORDER BY name").fetchall()
        return "המחירון:\n" + "\n".join(f"{n} · {shek(g)}" for n, g in rows) if rows else "המחירון עדיין ריק."
    if sub == "set":
        if len(a) < 3:
            raise SystemExit("שימוש: price set \"שם\" מחיר")
        name, ag = norm(a[1]), to_ag(a[2])
        db.execute("INSERT OR REPLACE INTO prices(name, ag, updated) VALUES (?,?,?)", (name, ag, now().isoformat(timespec="seconds")))
        got = []
        for i, item, qty, _day in pending(db):
            if norm(item) == name or name in norm(item):
                db.execute("UPDATE entries SET unit_ag=?, amount_ag=?, item=? WHERE id=?", (ag, -ag * qty, name, i))
                got.append(f"#{i} {name} ×{qty} = {shek(ag * qty)}")
        db.commit()
        out = f"המחיר של {name} עודכן: {shek(ag)} (רישומים קודמים לא שונו)."
        if got:
            out += "\nרישומים שחיכו למחיר נכנסו ליתרה:\n" + "\n".join(got) + "\n" + bal_line(db)
        return out
    if sub == "del":
        n = norm(a[1]) if len(a) > 1 else ""
        r = db.execute("DELETE FROM prices WHERE name=?", (n,)).rowcount  # a price list row is a setting, not a record of money
        db.commit()
        return f"{n} הוסר מהמחירון." if r else f"{n} לא נמצא במחירון."
    raise SystemExit("שימוש: price list | set | del")


def cmd_void(db, a):
    if not a:
        raise SystemExit("חסר מספר רישום או last")
    if a[0] == "last":
        r = db.execute("SELECT id FROM entries WHERE voided=0 ORDER BY id DESC LIMIT 1").fetchone()
        if not r:
            raise SystemExit("אין רישומים לביטול")
        i = r[0]
    else:
        i = int(a[0].lstrip("#"))
    r = db.execute("SELECT item, qty, amount_ag, voided FROM entries WHERE id=?", (i,)).fetchone()
    if not r:
        raise SystemExit(f"אין רישום #{i}")
    if r[3]:
        return f"רישום #{i} כבר מבוטל.\n" + bal_line(db)
    db.execute("UPDATE entries SET voided=1 WHERE id=?", (i,))
    db.commit()
    return f"בוטל רישום #{i}: {r[0]}{' ×' + str(r[1]) if r[1] else ''} {shek(r[2], True) if r[2] is not None else ''} (נשמר בהיסטוריה)\n" + bal_line(db)


def cmd_kiosk_balance(db, a):
    if not a:
        raise SystemExit("חסר הסכום שהמוכר אומר")
    s, o = to_ag(a[0]), balance(db)
    db.execute("INSERT INTO seller_checks(ts, seller_ag, ours_ag) VALUES (?,?,?)", (now().isoformat(timespec="seconds"), s, o))
    db.commit()
    d = s - o
    if d == 0:
        return f"הצלבה: אצל המוכר {shek(s)} ואצלנו {shek(o)}. מתאים בדיוק ✅"
    who = "אצל המוכר יש *יותר* ממה שחישבנו (ייתכן שלא דיווחנו על הפקדה, או שלא רשמנו שיקול)" if d > 0 else "אצל המוכר יש *פחות* ממה שחישבנו (ייתכן שלקחו משהו שלא רשמנו)"
    return f"הצלבה: אצל המוכר {shek(s)}, אצלנו {shek(o)}, הפרש {shek(d, True)}.\n{who}.\nכדאי לבקש מהמוכר פירוט של הלקיחות מאז ההצלבה הקודמת ולהשוות אותו לרשימה שלנו (status)."


def cmd_set_balance(db, a):
    """Two steps (owner 28.11): `set-balance <amount>` only shows what would change; `set-balance --confirm` applies the last proposal,
    after the owner said yes. A proposal older than an hour, or made against a ledger that has changed since, is refused."""
    db.execute("CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, target_ag INTEGER, base_ag INTEGER, note TEXT, done INTEGER DEFAULT 0)")
    cur = balance(db)
    if a and a[0] == "--confirm":
        r = db.execute("SELECT id, ts, target_ag, base_ag, note FROM proposals WHERE done=0 ORDER BY id DESC LIMIT 1").fetchone()
        if not r:
            raise SystemExit("אין הצעה ממתינה לאישור")
        if (now() - dt.datetime.fromisoformat(r[1])).total_seconds() > 3600 or r[3] != cur:
            db.execute("UPDATE proposals SET done=2 WHERE id=?", (r[0],))
            db.commit()
            raise SystemExit("ההצעה ישנה או שהקופה השתנתה מאז. נציע מחדש עם היתרה העדכנית.")
        delta = r[2] - cur
        c = db.execute("INSERT INTO entries(ts, day, kind, item, amount_ag, note) VALUES (?,?,?,?,?,?)",
                       (now().isoformat(timespec="seconds"), now().date().isoformat(), "adjust", "תיקון יתרה", delta, r[4]))
        db.execute("UPDATE proposals SET done=1 WHERE id=?", (r[0],))
        db.commit()
        return f"היתרה עודכנה (רישום #{c.lastrowid}, תיקון {shek(delta, True)} על החישוב הקודם {shek(cur)}).\n" + bal_line(db)
    if not a:
        raise SystemExit("חסרה היתרה האמיתית")
    target = to_ag(a[0])
    note = " ".join(a[1:]) or "עדכון יתרה על ידי אבא"
    if target == cur:
        return "היתרה שלנו כבר זהה: " + bal_line(db)
    db.execute("INSERT INTO proposals(ts, target_ag, base_ag, note) VALUES (?,?,?,?)", (now().isoformat(timespec="seconds"), target, cur, note))
    db.commit()
    return (f"הצעה, עוד לא בוצע: היתרה שלנו עכשיו {shek(cur)}, והיתרה שנאמרה {shek(target)}, כלומר תיקון של {shek(target - cur, True)}.\n"
            "לשאול את אבא אם לבצע. אחרי שאמר כן: set-balance --confirm")


def cmd_report(db, a):
    days = int(a[0]) if a else 7
    since = (now().date() - dt.timedelta(days=days - 1)).isoformat()
    by_item = db.execute("SELECT item, sum(qty), -sum(amount_ag) FROM entries WHERE voided=0 AND kind='buy' AND amount_ag IS NOT NULL AND day>=? "
                         "GROUP BY item ORDER BY 3 DESC", (since,)).fetchall()
    by_day = db.execute("SELECT day, -sum(amount_ag) FROM entries WHERE voided=0 AND kind='buy' AND amount_ag IS NOT NULL AND day>=? GROUP BY day ORDER BY day", (since,)).fetchall()
    dep = db.execute("SELECT coalesce(sum(amount_ag),0) FROM entries WHERE voided=0 AND kind='deposit' AND day>=?", (since,)).fetchone()[0]
    total = sum(x[2] for x in by_item)
    out = [f"סיכום {days} הימים האחרונים: נצרכו *{shek(total)}*" + (f", הופקדו {shek(dep)}" if dep else "")]
    if by_item:
        out += ["\nלפי פריט:"] + [f"{i} ×{q} · {shek(s)}" for i, q, s in by_item]
    if by_day:
        out += ["\nלפי יום:"] + [f"{d[8:]}/{d[5:7]} · {shek(s)}" for d, s in by_day]
    return "\n".join(out)


def cmd_daily(db, _a):
    t = now().date()
    yday = (t - dt.timedelta(days=1)).isoformat()
    week_start = t - dt.timedelta(days=(t.weekday() + 1) % 7)  # Sunday
    y = db.execute("SELECT coalesce(-sum(amount_ag),0) FROM entries WHERE voided=0 AND kind='buy' AND amount_ag IS NOT NULL AND day=?", (yday,)).fetchone()[0]
    w = db.execute("SELECT coalesce(-sum(amount_ag),0) FROM entries WHERE voided=0 AND kind='buy' AND amount_ag IS NOT NULL AND day>=?", (week_start.isoformat(),)).fetchone()[0]
    b = balance(db)
    out = ["☀️ בוקר טוב ריף! הסיכום היומי של סינוס שומר הקופה:",
           f"אתמול ({(t - dt.timedelta(days=1)).strftime('%d/%m')}): נצרכו {shek(y)}",
           f"מתחילת השבוע: נצרכו {shek(w)}",
           bal_line(db) + (" ← יש כרגע מינוס, והכל בסדר, אבל כדאי שנדבר עם אבא" if b < 0 else " לניצול")]
    p = pending(db)
    if p:
        out.append("עדיין חסר מחיר ל: " + ", ".join(x[1] for x in p))
    out.append("\nואם מתחשק לך לדעת: למרות שאבא תימני, הוא ידאג שלא יחסר לך כלום 💛")
    return "\n".join(out)


CMDS = {"status": cmd_status, "buy": cmd_buy, "deposit": cmd_deposit, "price": cmd_price, "void": cmd_void,
        "kiosk-balance": cmd_kiosk_balance, "set-balance": cmd_set_balance, "report": cmd_report, "daily": cmd_daily}


def run(argv):
    if not argv or argv[0] not in CMDS:
        return __doc__
    db = con()
    try:
        return CMDS[argv[0]](db, argv[1:])
    finally:
        db.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(run(sys.argv[1:]))
    except SystemExit as e:
        print(e if isinstance(e.code, str) else "")
        sys.exit(1 if isinstance(e.code, str) else 0)
