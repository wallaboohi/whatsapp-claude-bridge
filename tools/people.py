"""Names DB (agent.db `people`, owner 18.11): who is behind a phone / LID.

  uv run -q --no-project python -I -X utf8 tools/people.py find <name|phone|lid>
  uv run -q --no-project python -I -X utf8 tools/people.py who <name|phone|lid>   (primary = phone contact; 4 sources compared)
  uv run -q --no-project python -I -X utf8 tools/people.py nick <phone|lid> <utf8-file with the nickname>
  uv run -q --no-project python -I -X utf8 tools/people.py role <phone|lid> <utf8-file with the role>
  uv run -q --no-project python -I -X utf8 tools/people.py extra <phone|lid> <utf8-file with free text / JSON>
  uv run -q --no-project python -I -X utf8 tools/people.py sync-segment [--dry]   (role + sheet name from segment D, see below)
  uv run -q --no-project python -I -X utf8 tools/people.py report                 (who in the company sheet is not resolved)
  uv run -q --no-project python -I -X utf8 tools/people.py refresh

Columns: contact_name (owner's phone contacts), push_name (what the person calls himself in WhatsApp), nickname = כינוי (owner's),
role = תפקיד, sheet_name = the name in the company sheet, extra = spare column for future data (owner 27.11).
The agent rebuilds contact_name/push_name every 10 minutes; nickname, role, sheet_name and extra are only set here and never overwritten.

sync-segment copies, per phone, from C:/Users/walla/ppe-tracker/segment_d_state/segment_d.db `people` (the segment's identity table that
automations work on): sheet_name when empty, role when empty (the segment role wins; the company sheet's "תפקיד" column
(tab משכורות, copy in agent/home/sheet_roles.json, see agent/home/SHEET-KNOWLEDGE.md) is only a fallback, marked in `extra`).
It never touches segment_d.db and never guesses.
"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("WA_AGENT_DB") or os.path.join(ROOT, "agent", "agent.db")
SEG_DB = os.environ.get("WA_SEGMENT_DB") or "C:/Users/walla/ppe-tracker/segment_d_state/segment_d.db"
SALARY_ROLES = os.path.join(ROOT, "agent", "home", "sheet_roles.json")  # [[role, name, note], ...] company sheet, tab משכורות
COLS = (("role", "TEXT"), ("sheet_name", "TEXT"), ("extra", "TEXT"), ("notes", "TEXT"))  # notes = הערות הקשר של יקיר (27.11)


def ensure(db):
    have = {r[1] for r in db.execute("PRAGMA table_info(people)")}
    for c, t in COLS:
        if c not in have:
            db.execute(f"ALTER TABLE people ADD COLUMN {c} {t}")


def _seg():
    if not os.path.exists(SEG_DB):
        return {}
    with sqlite3.connect(f"file:{SEG_DB}?mode=ro", uri=True, timeout=10) as s:
        return {r[0]: r for r in s.execute("SELECT sheet_name, contact_name, nickname, phone, role, confirmed FROM people")}


def _sheet_roles():
    try:
        return {r[1].strip(): (r[0] or "").strip() for r in json.load(open(SALARY_ROLES, encoding="utf-8"))
                if len(r) > 1 and r[1].strip()}
    except (OSError, ValueError):
        return {}


def sync_segment(db, dry=False):
    seg, sroles = _seg(), _sheet_roles()
    done, miss = [], []
    seen = {}
    # the spelling used in the company sheet (and the confirmed row) goes first; other spellings of the same phone are kept in `extra`
    for name, (_n, contact, nick, phone, role, conf) in sorted(seg.items(), key=lambda kv: (kv[0] not in sroles, -(kv[1][5] or 0))):
        row = db.execute("SELECT id, role, sheet_name, extra FROM people WHERE phone = ?", (phone,)).fetchone()
        if not row:
            miss.append(f"{name}: הטלפון לא במאגר הגשר")
            continue
        pid, cur_role, cur_sheet, extra = row
        sets = {}
        if phone in seen and seen[phone] != name:
            note = f"כתיב נוסף בקובץ: {name}"
            if note not in (extra or ""):
                sets["extra"] = ((extra + " | ") if extra else "") + note
            done.append(f"{name}: {note}")
            if sets and not dry:
                db.execute("UPDATE people SET extra=? WHERE id=?", (sets["extra"], pid))
            continue
        seen[phone] = name
        if not cur_sheet:
            sets["sheet_name"] = name
        # owner 27.11 14:38: the company file's role column (tab משכורות) is the source; the segment role is only a fallback
        new_role, src = sroles.get(name, ""), "משכורות"
        if not new_role:
            new_role, src = (role or "").strip(), "segment_d"
        if new_role and (cur_role or "").strip() != new_role:
            sets["role"] = new_role
            tag = f"תפקיד מקובץ החברה (משכורות) 27.11" if src == "משכורות" else ""
            if (cur_role or "").strip():
                tag = (tag or "תפקיד עודכן") + f"; היה: {cur_role.strip()}"
            if tag:
                sets["extra"] = ((extra + " | ") if extra else "") + tag
        if sets:
            done.append(f"{name}: " + ", ".join(f"{k}={v}" for k, v in sets.items() if k != "extra"))
            if not dry:
                db.execute("UPDATE people SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE id=?", (*sets.values(), pid))
    return done, miss


def report(db):
    seg = _seg()
    sroles = _sheet_roles()
    print("שמות מקובץ החברה (לשונית משכורות) שאין להם זהות במאגר המקטע (segment_d.people):")
    for n, r in sroles.items():
        parts = n.split()
        if n in seg or any(parts[0] == k.split()[0] and parts[-1] == k.split()[-1] for k in seg):
            continue
        a, b = "%" + parts[0] + "%", "%" + parts[-1] + "%"
        c = db.execute("SELECT contact_name, push_name FROM people WHERE (contact_name LIKE ? OR push_name LIKE ?) AND "
                       "(push_name LIKE ? OR contact_name LIKE ?) LIMIT 3", (a, a, b, b)).fetchall()
        print(f"- {n} (תפקיד בקובץ: {r or '-'}) — מועמדים: " + ("; ".join(f"{x or '-'} / {y or '-'}" for x, y in c) if c else "אין"))
    print("אנשי מקטע בלי תפקיד בשום מקור:")
    for k, v in seg.items():
        if not (v[4] or "").strip() and not sroles.get(k):
            print(f"- {k}")
    print("סתירות בין תפקיד במאגר המקטע לתפקיד בקובץ החברה:")
    for k, v in seg.items():
        if (v[4] or "").strip() and sroles.get(k) and v[4].strip() != sroles[k]:
            print(f"- {k}: מאגר המקטע '{v[4]}' / קובץ '{sroles[k]}'")


def main(a):
    if not a:
        print(__doc__)
        return 2
    if a[0] == "refresh":
        sys.path.insert(0, os.path.join(ROOT, "agent"))
        os.chdir(os.path.join(ROOT, "agent"))
        import agent  # noqa: E402  (module import does not start the loop)
        agent.people_refresh(force=True)
        print("ok")
        return 0
    with sqlite3.connect(DB, timeout=10) as db:
        ensure(db)
        cols = "id, phone, lid, contact_name, push_name, nickname, role"
        notes_of = lambda i: (db.execute("SELECT notes FROM people WHERE id = ?", (i,)).fetchone() or [""])[0] or ""
        if a[0] == "find" and len(a) > 1:
            q = f"%{a[1]}%"
            for r in db.execute(f"SELECT {cols} FROM people WHERE id LIKE ? OR phone LIKE ? OR lid LIKE ? OR contact_name LIKE ? "
                                "OR push_name LIKE ? OR nickname LIKE ? OR role LIKE ? OR sheet_name LIKE ? LIMIT 30", (q,) * 8):
                print(" | ".join(str(x or "") for x in r))
            return 0
        if a[0] == "who" and len(a) > 1:
            # owner 23.11: primary name = the owner's phone contact; the other sources are only for comparison / fallback
            q = f"%{a[1]}%"
            wdb = os.path.join(ROOT, "whatsapp-bridge", "store", "whatsapp.db")
            for r in db.execute(f"SELECT {cols} FROM people WHERE id LIKE ? OR phone LIKE ? OR lid LIKE ? OR contact_name LIKE ? "
                                "OR push_name LIKE ? OR nickname LIKE ? OR sheet_name LIKE ? LIMIT 10", (q,) * 7):
                _id, phone, lid, contact, push, nick, role = r
                biz = ""
                try:
                    with sqlite3.connect(f"file:{wdb}?mode=ro", uri=True) as w:
                        row = w.execute("SELECT business_name FROM whatsmeow_contacts WHERE their_jid LIKE ? OR their_jid LIKE ? LIMIT 1",
                                        (f"{phone}@%" if phone else "x", f"{lid}@%" if lid else "x")).fetchone()
                        biz = (row[0] if row else "") or ""
                except sqlite3.Error:
                    pass
                srcs = [("איש קשר בטלפון", contact), ("שם בווצאפ", push), ("שם עסק", biz), ("כינוי של יקיר", nick)]
                main = next(((n, lab) for lab, n in srcs if n), None)
                print(f"שם עיקרי: {main[0]} (מקור: {main[1]})" if main else "איש קשר לא מזוהה")
                print("  השוואה: " + " | ".join(f"{lab}: {n or '-'}" for lab, n in srcs) + (f" | תפקיד: {role}" if role else ""))
                if notes_of(_id):
                    print("  הערות: " + notes_of(_id))
            return 0
        if a[0] in ("nick", "role", "extra", "notes") and len(a) > 2:
            col = {"nick": "nickname", "role": "role", "extra": "extra", "notes": "notes"}[a[0]]
            val = open(a[2], encoding="utf-8").read().strip()
            n = db.execute(f"UPDATE people SET {col} = ? WHERE id = ? OR phone = ? OR lid = ?", (val, a[1], a[1], a[1])).rowcount
            print(f"updated {n}")
            return 0 if n else 1
        if a[0] == "sync-segment":
            dry = "--dry" in a
            done, miss = sync_segment(db, dry)
            print(("(dry) " if dry else "") + f"עודכנו {len(done)}:")
            print("\n".join("- " + d for d in done))
            if miss:
                print("לא עודכנו:\n" + "\n".join("- " + m for m in miss))
            return 0
        if a[0] == "report":
            report(db)
            return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
