"""ONE identity path for the whole bridge (owner 27.11.2026 20:47).

Every place that shows or addresses a person goes through here. Display name, in this order, never a number / LID:
  1. the name as written in the company file  = segment_d.db `people`.sheet_name (the master; first + last name)
  2. the name saved in the owner's phone contacts (agent.db people.contact_name)
  3. the name the person shows in WhatsApp (agent.db people.push_name)
  else UNKNOWN ("איש קשר לא מזוהה") - ask the owner, never guess.
(nickname is a lookup alias only, not a display name.)

  from identity import display_name, names      (tools/ on the path; agent.py loads it by path)
  python tools/identity.py <name|phone|lid|jid>
"""
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_DB = os.environ.get("WA_AGENT_DB") or os.path.join(ROOT, "agent", "agent.db")
SEG_DB = os.environ.get("WA_SEGMENT_DB") or "C:/Users/walla/ppe-tracker/segment_d_state/segment_d.db"
UNKNOWN = "איש קשר לא מזוהה"
_MARKS = "\u200f\u200e\u202a\u202b\u202c\u202d\u202e"


def _clean(n):
    n = (n or "").strip().strip(_MARKS).strip()
    return "" if not n or re.fullmatch(r"[+\d\s()-]+", n) else (n or "")


def _digits(k):
    return re.sub(r"\D", "", str(k or "").split("@")[0])


def names():
    """{phone | phone2 | lid | agent id : display name} from the master + the contacts layer."""
    out, master = {}, {}
    try:
        with sqlite3.connect(f"file:{SEG_DB}?mode=ro", uri=True, timeout=10) as s:
            have = {r[1] for r in s.execute("PRAGMA table_info(people)")}
            p2 = "phone2" if "phone2" in have else "NULL"
            for sheet, p1, p2v in s.execute(f"SELECT sheet_name, phone, {p2} FROM people"):
                for p in (p1, p2v):
                    if p and sheet:
                        master[_digits(p)] = sheet.strip()
    except sqlite3.Error:
        pass
    try:
        with sqlite3.connect(f"file:{AGENT_DB}?mode=ro", uri=True, timeout=10) as a:
            for pid, phone, lid, contact, push in a.execute("SELECT id, phone, lid, contact_name, push_name FROM people"):
                n = master.get(_digits(phone)) or master.get(_digits(pid)) or _clean(contact) or _clean(push)
                if n:
                    for k in (pid, phone, lid):
                        if k:
                            out.setdefault(str(k), n)
    except sqlite3.Error:
        pass
    for p, n in master.items():
        out.setdefault(p, n)
    return out


def display_name(key, _names=None):
    """Name for a phone / LID / JID; UNKNOWN when nothing is known (never the number)."""
    return (_names if _names is not None else names()).get(_digits(key)) or UNKNOWN


def mobile_for(name):
    """The WhatsApp mobile number (digits, 972...) of a person given by name; None when unknown or ambiguous.
    Owner 27.11: a send goes to the person's mobile, never to a LID or another number. Master first, then the contacts layer."""
    q = (name or "").strip()
    if not q or _digits(q) == q:
        return None
    found = set()
    for db, sql in ((SEG_DB, "SELECT phone, phone2 FROM people WHERE sheet_name=?1 OR contact_name=?1 OR nickname=?1"),
                    (AGENT_DB, "SELECT phone, NULL FROM people WHERE contact_name=?1 OR push_name=?1 OR sheet_name=?1 OR nickname=?1")):
        if not os.path.exists(db):
            continue
        try:
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10) as c:
                try:
                    rows = c.execute(sql, (q,)).fetchall()
                except sqlite3.Error:
                    rows = c.execute(sql.replace(", phone2", ", NULL"), (q,)).fetchall()
        except sqlite3.Error:
            continue
        for r in rows:
            for ph in r:
                d = _digits(ph)
                if d.startswith("972") and len(d) == 12 and d[3] == "5":
                    found.add(d)
        if found:
            break
    return found.pop() if len(found) == 1 else None


if __name__ == "__main__":
    q = " ".join(sys.argv[1:])
    if not q:
        print(__doc__)
        sys.exit(2)
    n = names()
    hit = n.get(_digits(q)) if _digits(q) else None
    print(hit or ", ".join(sorted({v for v in n.values() if q in v})) or UNKNOWN)
