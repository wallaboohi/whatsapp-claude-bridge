"""ONE identity path for the whole bridge (owner 27.11.2026 20:47).

Every place that shows or addresses a person goes through here. Display name, in this order, never a number / LID:
  1. the name as written in the company file  = segment_d.db `people`.sheet_name (the master; first + last name)
  2. the name saved in the owner's phone contacts (agent.db people.contact_name)
  3. the name the person shows in WhatsApp (agent.db people.push_name)
  else UNKNOWN ("איש קשר לא מזוהה") - ask the owner, never guess.
(nickname is a lookup alias only, not a display name.)

  from identity import display_name, names      (tools/ on the path; agent.py loads it by path)
  python tools/identity.py <name|phone|lid|jid>
  python tools/identity.py important            the important people (one list for every alert: calls, WhatsApp, SMS, mail)
  python tools/identity.py important-add '{"name":"..","phones":[..],"emails":[..],"why":".."}'   /  important-remove <name|phone|email>
  python tools/identity.py email <address>      the bridge's name for an email address
  python tools/identity.py sync-google          Google contacts of every mailbox -> agent/google_contacts.json (emails -> people)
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


# ---------- important people + email identities (owner 28.11: "נהל מנגנון אנשים חשובים, משולב במנגנון הזהויות, שמזהה את האנשים
# החשובים למטרת התראות מכל הגשר ... ושדרג שיכיל את הגישורים החדשים") ----------
# ONE list for every alert of the bridge (missed call, WhatsApp message, SMS, mail):
#   config "important_people": [{"name": "...", "phones": ["972..."], "emails": ["a@b.c"], "why": "..."}]   (all fields optional)
#   + the older config "push_important" (phones or names, kept as is);
#   emails are found by themselves: the phone's contacts (agent/phone.db) and Google contacts of every connected mailbox
#   (agent/google_contacts.json, `identity.py sync-google`).
import json  # noqa: E402

CONFIG = os.path.join(ROOT, "agent", "config.json")
PHONE_DB = os.path.join(ROOT, "agent", "phone.db")
GCONTACTS = os.path.join(ROOT, "agent", "google_contacts.json")
# the owner's list, kept by words ("הוסף את X לחשובים" -> important-add); local only, read fresh every time
IMPORTANT_FILE = os.path.join(ROOT, "agent", "important_people.json")


def _important_file():
    try:
        return json.load(open(IMPORTANT_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def important_add(entry):
    """Add or update one important person {name, phones, emails, why} (matched by name, else by a shared phone/email)."""
    lst = _important_file()
    e = {"name": (entry.get("name") or "").strip(), "phones": [_digits(p) for p in entry.get("phones") or [] if _digits(p)],
         "emails": [x.strip().lower() for x in entry.get("emails") or [] if "@" in x], "why": entry.get("why") or ""}
    if not e["name"] and e["phones"]:
        e["name"] = display_name(e["phones"][0])
    for old in lst:
        if (e["name"] and old.get("name") == e["name"]) or set(old.get("phones") or []) & set(e["phones"]) or set(old.get("emails") or []) & set(e["emails"]):
            old["phones"] = sorted(set(old.get("phones") or []) | set(e["phones"]))
            old["emails"] = sorted(set(old.get("emails") or []) | set(e["emails"]))
            old["why"] = e["why"] or old.get("why", "")
            old["name"] = old.get("name") or e["name"]
            break
    else:
        lst.append(e)
    json.dump(lst, open(IMPORTANT_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return e


def important_remove(name_or_key):
    """Remove from the owner's list (important_people.json) and, for a phone, note it so the older push_important entry is skipped too."""
    k = str(name_or_key or "").strip()
    lst = _important_file()
    keep = [p for p in lst if not (p.get("name") == k or (_digits(k) and _tail(k) in {_tail(x) for x in p.get("phones") or []})
                                   or k.lower() in (p.get("emails") or []))]
    removed = len(lst) - len(keep)
    off = {"_removed": True, "name": k}
    if _digits(k) or not removed:
        keep.append(off)  # a tombstone: also hides a push_important / config entry with this name or phone
    json.dump(keep, open(IMPORTANT_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return removed


def _cfg():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _tail(d):
    d = _digits(d)
    return d[-9:] if len(d) >= 9 else d


def google_contacts():
    try:
        return json.load(open(GCONTACTS, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _phone_contacts():
    """[(name, [emails], [phones])] from the phone catalog (phone.db)."""
    out = []
    if not os.path.exists(PHONE_DB):
        return out
    try:
        with sqlite3.connect(f"file:{PHONE_DB}?mode=ro", uri=True, timeout=10) as c:
            phones = {}
            for cid, ph in c.execute("SELECT contact_id, phone FROM contact_phones"):
                phones.setdefault(cid, []).append(ph)
            for cid, name, emails in c.execute("SELECT contact_id, display_name, emails FROM contacts"):
                out.append((name or "", [e.strip().lower() for e in (emails or "").split(";") if "@" in e], phones.get(cid, [])))
    except sqlite3.Error:
        pass
    return out


def _all_contacts():
    """Every known (name, emails, phones): Google contacts of all mailboxes + the phone's contacts."""
    rows = [(g.get("name") or "", [e.lower() for e in g.get("emails") or []], g.get("phones") or []) for g in google_contacts()]
    return rows + _phone_contacts()


def important(cfg=None, _names=None):
    """The important people, each {name, phones, emails, why}, with emails and phones joined from every contacts source."""
    cfg = cfg if cfg is not None else _cfg()
    nm = _names if _names is not None else names()
    people = []
    own = _important_file()
    gone = {str(e.get("name") or "").strip() for e in own if e.get("_removed")}
    gone_tails = {_tail(g) for g in gone if _digits(g)}
    for e in [x for x in own if not x.get("_removed")] + list(cfg.get("important_people") or []):
        if e.get("name") in gone or any(_tail(p) in gone_tails for p in e.get("phones") or []):
            continue
        if any(p["name"] and p["name"] == e.get("name") for p in people):
            continue
        people.append({"name": e.get("name") or "", "phones": [_digits(p) for p in e.get("phones") or [] if _digits(p)],
                       "emails": [x.lower() for x in e.get("emails") or []], "why": e.get("why") or ""})
    for x in cfg.get("push_important") or []:
        x = str(x).strip()
        if not x or x in gone or (_digits(x) == x and _tail(x) in gone_tails):
            continue
        if _digits(x) == x:
            if not any(_tail(x) in map(_tail, p["phones"]) for p in people):
                n = display_name(x, nm)
                if n not in gone:
                    people.append({"name": n, "phones": [x], "emails": [], "why": "push_important"})
        elif not any(p["name"] == x for p in people):
            people.append({"name": x, "phones": [], "emails": [], "why": "push_important"})
    contacts = _all_contacts()
    for p in people:
        if not p["name"] and p["phones"]:
            p["name"] = display_name(p["phones"][0], nm)
        tails = {_tail(ph) for ph in p["phones"]}
        for cname, emails, phones in contacts:
            if (tails and tails & {_tail(ph) for ph in phones}) or (p["name"] and cname and cname == p["name"]):
                p["emails"] = sorted(set(p["emails"]) | set(emails))
                p["phones"] = sorted(set(p["phones"]) | {_digits(ph) for ph in phones if _digits(ph)})
    return people


def is_important(key, people=None):
    """The important person behind a phone / JID / LID / email / name, or None."""
    k = str(key or "").strip()
    if not k:
        return None
    people = people if people is not None else important()
    low, tail = k.lower(), _tail(k)
    for p in people:
        if "@" in low and not low.endswith(("@s.whatsapp.net", "@lid", "@g.us")) and low in p["emails"]:
            return p
        if tail and len(tail) >= 7 and tail in {_tail(ph) for ph in p["phones"]}:
            return p
        if p["name"] and (low == p["name"].lower() or (len(p["name"]) > 2 and p["name"] in k)):
            return p
    return None


def who_email(addr, people=None):
    """The bridge's name for an email address (important people, Google contacts, the phone's contacts), or ''."""
    a = (addr or "").strip().lower()
    if "@" not in a:
        return ""
    p = is_important(a, people)
    if p:
        return p["name"]
    for cname, emails, phones in _all_contacts():
        if a in emails:
            if phones:
                n = display_name(phones[0])
                if n != UNKNOWN:
                    return n
            return cname
    return ""


def sync_google():
    """Google contacts (names, emails, phones) of every mailbox whose token has a contacts scope -> agent/google_contacts.json."""
    import subprocess
    out, accounts = [], []
    sec = os.path.join(ROOT, "secrets")
    for f in sorted(os.listdir(sec)) if os.path.isdir(sec) else []:
        if f.startswith("gmail-") and f.endswith(".json") and not f.startswith("gmail-client"):
            accounts.append(f[6:-5])
    for acc in accounts:
        for res, method, extra in (("people.connections.list", "connections", {"resourceName": "people/me", "personFields": "names,emailAddresses,phoneNumbers"}),
                                   ("otherContacts.list", "otherContacts", {"readMask": "names,emailAddresses,phoneNumbers"})):
            token = None
            for _ in range(20):
                params = dict(extra, pageSize=1000, **({"pageToken": token} if token else {}))
                r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "tools", "google_api.py"), "call", acc, "people", "v1", res,
                                    json.dumps(params)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                try:
                    data = json.loads(r.stdout)
                except ValueError:
                    break
                for c in data.get(method) or []:
                    emails = [e.get("value", "").lower() for e in c.get("emailAddresses") or [] if e.get("value")]
                    if not emails:
                        continue
                    out.append({"account": acc, "name": ((c.get("names") or [{}])[0].get("displayName") or ""),
                                "emails": emails, "phones": [_digits(p.get("canonicalForm") or p.get("value")) for p in c.get("phoneNumbers") or []]})
                token = data.get("nextPageToken")
                if not token:
                    break
    json.dump(out, open(GCONTACTS, "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({"contacts_with_email": len(out), "accounts": accounts}, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1:2] == ["important"]:
        print(json.dumps(important(), ensure_ascii=False, indent=1))
        sys.exit(0)
    if sys.argv[1:2] == ["important-add"]:  # important-add '{"name": "...", "phones": [...], "emails": [...], "why": "..."}'
        print(json.dumps(important_add(json.loads(sys.argv[2])), ensure_ascii=False))
        sys.exit(0)
    if sys.argv[1:2] == ["important-remove"]:
        print(json.dumps({"removed": important_remove(" ".join(sys.argv[2:]))}))
        sys.exit(0)
    if sys.argv[1:2] == ["email"]:
        print(who_email(sys.argv[2]) or UNKNOWN)
        sys.exit(0)
    if sys.argv[1:2] == ["sync-google"]:
        sync_google()
        sys.exit(0)
    q = " ".join(sys.argv[1:])
    if not q:
        print(__doc__)
        sys.exit(2)
    n = names()
    hit = n.get(_digits(q)) if _digits(q) else None
    print(hit or ", ".join(sorted({v for v in n.values() if q in v})) or UNKNOWN)
