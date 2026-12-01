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
SEG_DB = os.environ.get("WA_SEGMENT_DB") or "<<YB_HOME_FWD>>/ppe-tracker/segment_d_state/segment_d.db"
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
    if not found:  # owner 28.11: a nickname from the identity legend ("בקטוס" -> Rif's mobile)
        for p in who_is(q):
            for ph in p.get("phones") or []:
                if ph.startswith("972") and len(ph) == 12 and ph[3] == "5":
                    found.add(ph)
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
    # owner 28.11: "הרשאה לכל אנשי הקשר מכל הסוגים ומכל המקומות" — saved contacts (with nicknames), "other contacts" (everyone mailed),
    # and the organisation's directory (4M Workspace) — every contact, not only those with an email
    sources = (("people.connections.list", "connections", {"resourceName": "people/me", "personFields": "names,nicknames,emailAddresses,phoneNumbers"}),
               ("otherContacts.list", "otherContacts", {"readMask": "names,emailAddresses,phoneNumbers"}),
               ("people.listDirectoryPeople", "people", {"readMask": "names,nicknames,emailAddresses,phoneNumbers",
                                                         "sources": ["DIRECTORY_SOURCE_TYPE_DOMAIN_PROFILE", "DIRECTORY_SOURCE_TYPE_DOMAIN_CONTACT"]}))
    for acc in accounts:
        for res, method, extra in sources:
            token = None
            for _ in range(30):
                params = dict(extra, pageSize=1000, **({"pageToken": token} if token else {}))
                r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "tools", "google_api.py"), "call", acc, "people", "v1", res,
                                    json.dumps(params)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                try:
                    data = json.loads(r.stdout)
                except ValueError:
                    break
                for c in data.get(method) or []:
                    emails = [e.get("value", "").lower() for e in c.get("emailAddresses") or [] if e.get("value")]
                    phones = [_digits(p.get("canonicalForm") or p.get("value")) for p in c.get("phoneNumbers") or []]
                    names_ = [n.get("displayName") for n in c.get("names") or [] if n.get("displayName")]
                    nicks = [n.get("value") for n in c.get("nicknames") or [] if n.get("value")]
                    if not (emails or phones) or not (names_ or nicks or emails):
                        continue
                    out.append({"account": acc, "source": method, "name": (names_ or nicks or [""])[0], "aliases": names_[1:] + nicks,
                                "emails": emails, "phones": [p for p in phones if p]})
                token = data.get("nextPageToken")
                if not token:
                    break
    json.dump(out, open(GCONTACTS, "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({"contacts": len(out), "with_email": sum(1 for c in out if c["emails"]), "accounts": accounts}, ensure_ascii=False))


# ---------- the living identity legend (owner 28.11: "קובץ הזהויות חי: כל הזמן יחיה כינויים, ישווה ויוסיף למקרא כל זהות וזהות ...
# ריף בוחבוט / ריף ילדה שלי / ריפוש / בקטוס / חיים של אבא ... כל השמות והכינויים מוכנים נכון לכל הזהויות שיש בגשר שהם לא אני") ----------
# Every name a person is known by, from every source, merged into one identity (by phone, LID, email):
#   the company file (segment_d.db), the contacts layer (agent.db people), the phone's contacts + identities (phone.db), WhatsApp
#   contacts (whatsapp.db), the names of private chats (messages.db), Google contacts + the 4M directory (google_contacts.json),
#   the important people, and what was LEARNED (identity_learned.json: the owner's words, "a \ b \ c", or identity_alias_add).
# The owner himself is never in it. Rebuilt by the agent every 30 minutes (identity_legend_loop); learned aliases are never lost.
ALIASES = os.path.join(ROOT, "agent", "identity_aliases.json")
LEARNED = os.path.join(ROOT, "agent", "identity_learned.json")
LEGEND = os.path.join(ROOT, "agent", "home", "IDENTITIES.md")
WA_STORE = os.path.join(ROOT, "whatsapp-bridge", "store")


def _norm_alias(a):
    a = _clean(a)
    a = re.sub(r"\s+", " ", a.replace("‏", "").replace("‎", "")).strip(" -~.,'\"")
    return a if 1 < len(a) <= 60 and not re.fullmatch(r"[\W\d_]+", a) else ""


def _ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def _owner_tails():
    tails = set()
    try:
        with _ro(os.path.join(WA_STORE, "whatsapp.db")) as w:
            for (jid,) in w.execute("SELECT jid FROM whatsmeow_device"):
                tails.add(_tail(jid))
    except sqlite3.Error:
        pass
    for p in (_cfg().get("owner_phones") or []):
        tails.add(_tail(p))
    return {t for t in tails if t}


def learned():
    try:
        return json.load(open(LEARNED, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _records():
    """(keys, names, source): keys = phone tails / 'lid:..' / 'mail:..'; every source of the bridge."""
    recs = []
    lid2pn = {}
    try:
        with _ro(os.path.join(WA_STORE, "whatsapp.db")) as w:
            try:
                for lid, pn in w.execute("SELECT lid, pn FROM whatsmeow_lid_map"):
                    lid2pn[_digits(lid)] = _tail(pn)
            except sqlite3.Error:
                pass
            for jid, first, full, push, biz in w.execute("SELECT their_jid, first_name, full_name, push_name, business_name FROM whatsmeow_contacts"):
                d = _digits(jid)
                k = {lid2pn.get(d) or "", "lid:" + d if jid.endswith("@lid") else _tail(jid)} - {""}
                recs.append((k, [full, first, push, biz], "ווצאפ"))
    except sqlite3.Error:
        pass

    def key_of(phone=None, lid=None, pid=None):
        k = set()
        for p in (phone, pid):
            if p and _digits(p) and len(_digits(p)) >= 9 and not str(p).endswith("@lid"):
                k.add(_tail(p))
        if lid and _digits(lid):
            k.add("lid:" + _digits(lid))
            if lid2pn.get(_digits(lid)):
                k.add(lid2pn[_digits(lid)])
        return k
    try:
        with _ro(SEG_DB) as s:
            have = {r[1] for r in s.execute("PRAGMA table_info(people)")}
            p2 = "phone2" if "phone2" in have else "NULL"
            for sheet, contact, nick, p1, p2v in s.execute(f"SELECT sheet_name, contact_name, nickname, phone, {p2} FROM people"):
                recs.append((key_of(p1) | key_of(p2v), [sheet, contact, nick], "קובץ החברה"))
    except sqlite3.Error:
        pass
    try:
        with _ro(AGENT_DB) as a:
            have = {r[1] for r in a.execute("PRAGMA table_info(people)")}
            cols = ["id", "phone", "lid", "contact_name", "push_name", "nickname"] + [c for c in ("sheet_name",) if c in have]
            for row in a.execute(f"SELECT {', '.join(cols)} FROM people"):
                r = dict(zip(cols, row))
                recs.append((key_of(r["phone"], r["lid"], r["id"]), [r.get("sheet_name"), r["contact_name"], r["push_name"], r["nickname"]],
                             "אנשי קשר"))
    except sqlite3.Error:
        pass
    if os.path.exists(PHONE_DB):
        try:
            with _ro(PHONE_DB) as c:
                phones = {}
                for cid, ph in c.execute("SELECT contact_id, phone FROM contact_phones"):
                    phones.setdefault(cid, set()).add(_tail(ph))
                for cid, name, nicks, emails in c.execute("SELECT contact_id, display_name, nicknames, emails FROM contacts"):
                    k = set(phones.get(cid, set())) | {"mail:" + e.strip().lower() for e in (emails or "").split(";") if "@" in e}
                    recs.append((k, [name] + re.split(r"[;,]", nicks or ""), "טלפון"))
                for phone, lid, cn, wn, pn, nn, calln, n in c.execute(
                        "SELECT phone, lid, contact_name, wa_name, push_name, nickname, call_name, name FROM identities"):
                    recs.append((key_of(phone, lid), [cn, wn, pn, nn, calln, n], "טלפון"))
        except sqlite3.Error:
            pass
    try:
        with _ro(os.path.join(WA_STORE, "messages.db")) as m:
            for jid, name in m.execute("SELECT jid, name FROM chats WHERE (jid LIKE '%@s.whatsapp.net' OR jid LIKE '%@lid') AND name IS NOT NULL"):
                recs.append((key_of(None, jid if jid.endswith("@lid") else None, None if jid.endswith("@lid") else jid), [name], "שם שיחה"))
    except sqlite3.Error:
        pass
    for g in google_contacts():
        k = {_tail(p) for p in g.get("phones") or [] if _tail(p)} | {"mail:" + e for e in g.get("emails") or []}
        recs.append((k, [g.get("name")] + list(g.get("aliases") or []), "גוגל"))
    for p in important():
        k = {_tail(x) for x in p.get("phones") or []} | {"mail:" + e for e in p.get("emails") or []}
        recs.append((k, [p.get("name")], "חשובים"))
    for e in learned():
        k = {_tail(x) for x in e.get("phones") or [] if _tail(x)} | {"mail:" + x for x in e.get("emails") or []} | set(e.get("keys") or [])
        recs.append((k, list(e.get("aliases") or []), "נלמד"))
    return recs


def rebuild():
    """Merge every record into identities (union by any shared key), drop the owner, write identity_aliases.json + the legend."""
    recs = [(k, [n for n in (_norm_alias(x) for x in names_) if n], src) for k, names_, src in _records()]
    recs = [r for r in recs if r[0] and r[1]]
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for keys, _, _ in recs:
        ks = sorted(keys)
        for k in ks[1:]:
            parent[find(k)] = find(ks[0])
    # learned aliases given only by a NAME join the identity that already has that name
    by_name = {}
    for keys, nms, src in recs:
        if src != "נלמד":
            for n in nms:
                by_name.setdefault(n, set()).add(find(sorted(keys)[0]))
    groups = {}
    owner = _owner_tails()
    master = names()
    for keys, nms, src in recs:
        root = find(sorted(keys)[0])
        if src == "נלמד" and all(k.startswith("name:") for k in keys):
            hits = set().union(*[by_name.get(n, set()) for n in nms])
            if len(hits) == 1:
                root = hits.pop()
        g = groups.setdefault(root, {"keys": set(), "aliases": {}})
        g["keys"] |= keys
        for n in nms:
            g["aliases"].setdefault(n, set()).add(src)
    people = []
    removed = removed_aliases()
    for g in groups.values():
        tails = sorted(k for k in g["keys"] if not k.startswith(("lid:", "mail:", "name:")))
        if owner & set(tails):
            continue  # the owner is never in the legend
        disp = next((master.get(t) for t in ("972" + t9 for t9 in tails) if master.get(t)), None) or \
            max(g["aliases"], key=lambda n: (len(g["aliases"][n]), "קובץ החברה" in g["aliases"][n], len(n)))
        for n in [n for n in g["aliases"] if (n, disp) in removed or (n, "*") in removed]:
            g["aliases"].pop(n, None)
        if not g["aliases"]:
            continue
        srcs = sorted(set().union(*g["aliases"].values()))
        people.append({"name": disp, "aliases": sorted(g["aliases"], key=lambda n: (n != disp, n)),
                       "sources": {n: sorted(s) for n, s in g["aliases"].items()},
                       "phones": ["972" + t for t in tails if len(t) == 9], "lids": sorted(k[4:] for k in g["keys"] if k.startswith("lid:")),
                       "emails": sorted(k[5:] for k in g["keys"] if k.startswith("mail:")),
                       # owner 28.11: "אם אין לפחות 2-3 התאמות, הגשר מעיר: זיהוי לוקה בחסר" — independent sources that confirm this person
                       "confirmations": len(srcs), "confirmed_by": srcs, "weak": len(srcs) < 2})
    people.sort(key=lambda p: (-len(p["aliases"]), p["name"]))
    json.dump({"built": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "people": people},
              open(ALIASES, "w", encoding="utf-8"), ensure_ascii=False)
    write_legend(people)
    return {"identities": len(people), "with_several_names": sum(1 for p in people if len(p["aliases"]) > 1),
            "aliases": sum(len(p["aliases"]) for p in people), "learned": len(learned()),
            "weak": sum(1 for p in people if p["weak"]), "strong": sum(1 for p in people if p["confirmations"] >= 3)}


def removed_aliases():
    """{(alias, person or '*')} the owner took out ("הסר את הכינוי X"): never shown again, even if a source still has it."""
    return {(e.get("remove"), e.get("person") or "*") for e in learned() if e.get("remove")}


def alias_remove(alias, person=""):
    """The owner: "X is not Y" -> the alias is removed (from that person, or from everyone) and never learned again."""
    a = _norm_alias(alias)
    if not a:
        return {"removed": 0}
    hits = [p for p in who_is(person)] if person else []
    lst = learned()
    lst.append({"remove": a, "person": hits[0]["name"] if len(hits) == 1 else "", "source": "owner"})
    json.dump(lst, open(LEARNED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    people = legend_people()  # live
    for p in people:
        if a in p["aliases"] and (not hits or p["name"] == hits[0]["name"]) and len(p["aliases"]) > 1:
            p["aliases"].remove(a)
    try:
        data = json.load(open(ALIASES, encoding="utf-8"))
        data["people"] = people
        json.dump(data, open(ALIASES, "w", encoding="utf-8"), ensure_ascii=False)
    except (OSError, ValueError):
        pass
    return {"removed": 1, "alias": a, "person": hits[0]["name"] if len(hits) == 1 else "כולם"}


def identity_warning(p):
    """'' for a well identified person; a short Hebrew warning when fewer than 2 sources confirm them."""
    if not p or not p.get("weak"):
        return ""
    by = ", ".join(p.get("confirmed_by") or []) or "מקור אחד"
    return f"⚠️ זיהוי חלקי: רק מקור אחד מאשר את {p.get('name')} ({by}) — לוודא לפני פעולה"


def write_legend(people):
    """agent/home/IDENTITIES.md — the identity legend the bridge's AIs read (local, not in git)."""
    os.makedirs(os.path.dirname(LEGEND), exist_ok=True)
    lines = ["# מקרא זהויות (נבנה אוטומטית — tools/identity.py rebuild; לא לערוך ביד, להוסיף כינוי: identity.py alias-add)", "",
             "כל השמות והכינויים של כל אדם בגשר (חוץ מיקיר), מכל המקורות. שורה = זהות אחת. השם הראשון = שם התצוגה.",
             "✅ = 3+ מקורות מאשרים · ☑️ = 2 · ⚠️ = זיהוי חלקי (מקור אחד) — לוודא לפני שפונים או שולחים.", ""]
    for p in people:
        if len(p["aliases"]) < 2 and not p["emails"]:
            continue  # one name, no mail: nothing to explain (still searchable in identity_aliases.json)
        mark = "✅" if p.get("confirmations", 0) >= 3 else "☑️" if p.get("confirmations", 0) == 2 else "⚠️"
        extra = " · ".join(x for x in (", ".join(p["phones"][:3]), ", ".join(p["emails"][:3])) if x)
        lines.append(f"- {mark} **{p['name']}** — " + " / ".join(p["aliases"][1:] or ["—"]) + (f"  ({extra})" if extra else ""))
    open(LEGEND, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def legend_people():
    try:
        return json.load(open(ALIASES, encoding="utf-8")).get("people") or []
    except (OSError, ValueError):
        return []


def who_is(q, people=None):
    """Every identity a name / nickname / phone / email points to (exact alias first, then a whole-word match)."""
    q = (q or "").strip()
    if not q:
        return []
    people = people if people is not None else legend_people()
    low, tail = q.lower(), _tail(q) if len(_digits(q)) >= 9 else ""
    exact = [p for p in people if any(a.lower() == low for a in p["aliases"]) or (tail and "972" + tail in p["phones"])
             or low in p["emails"]]
    if exact:
        return exact
    return [p for p in people if any(re.search(r"(^|\s)" + re.escape(low) + r"($|\s)", a.lower()) for a in p["aliases"])][:10]


def alias_add(target, *aliases, source="owner"):
    """Teach the legend: `target` (a name the bridge knows, a phone or an email) is also called `aliases`. Kept forever (identity_learned.json)."""
    new = [a for a in (_norm_alias(x) for x in aliases) if a]
    if not new:
        return {"added": 0}
    hits = who_is(target)
    entry = {"aliases": new, "source": source, "target": target}
    if len(hits) == 1:
        p = hits[0]
        entry.update(phones=p["phones"], emails=p["emails"], keys=["lid:" + x for x in p["lids"]])
    elif _digits(target) and len(_digits(target)) >= 9:
        entry["phones"] = [_digits(target)]
    elif "@" in target:
        entry["emails"] = [target.lower()]
    else:
        entry["keys"] = ["name:" + _norm_alias(target)]
        entry["aliases"] = [_norm_alias(target)] + new
    lst = learned()
    lst.append(entry)
    json.dump(lst, open(LEARNED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"added": len(new), "person": hits[0]["name"] if len(hits) == 1 else None, "ambiguous": len(hits) > 1}


# a backslash, or a slash / pipe / = with spaces around it ("a / b"): "a/b" without spaces is a path, a date or a URL, never a list of names
SEP_RE = re.compile(r"\s*\\\s*|\s+[/|=]\s+")
NAME_PART = re.compile(r"^[A-Za-zא-ת][A-Za-zא-ת'\"׳״ \-]*$")


def learn_text(text, source="owner"):
    """The owner's words that describe one person by several names ("ריף בוחבוט \\ ריף ילדה שלי \\ ריפוש \\ בקטוס") -> learned aliases.
    A SHORT line made only of 2+ name parts (letters only: no digits, links, paths or code; 1-4 words each) split by \\ (or " / "),
    where at least one part is a name the legend knows; the others join it. Live 28.11: the control group is full of paths and code
    with slashes, and a loose rule learned "OpenAI" / "TOOLS ONLINE" — so every part must look like a name.
    Also: "הכינוי של X הוא Y", "X מכונה Y", "קוראים ל-X Y"."""
    out = []
    people = legend_people()
    for line in (text or "").splitlines():
        raw = [x.strip() for x in SEP_RE.split(line.strip())]
        parts = [p for p in (_norm_alias(x) for x in raw) if p]
        if (len(parts) >= 2 and len(parts) == len(raw) and len(line) <= 160 and all(NAME_PART.match(x) for x in raw)
                and all(len(p.split()) <= 4 for p in parts)):
            known = [p for p in parts if who_is(p, people)]
            if known:
                out.append(alias_add(known[0], *[p for p in parts if p != known[0]], source=source))
                continue
        m = re.search(r"(?:הכינוי של|לכינוי של)\s+(.+?)\s+(?:הוא|היא|זה)\s+(.+)$", line) or \
            re.search(r"^(.+?)\s+(?:מכונה|מכונה גם|נקרא גם|נקראת גם)\s+(.+)$", line) or \
            re.search(r"קוראים ל-?(.+?)\s+(?:גם\s+)?\"?(.+?)\"?$", line)
        alias = (m.group(2) if m else "").strip().strip('".,!?')
        if m and NAME_PART.match(alias) and len(alias.split()) <= 3 and who_is(_norm_alias(m.group(1)), people):
            out.append(alias_add(_norm_alias(m.group(1)), alias, source=source))
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["rebuild"]:
        print(json.dumps(rebuild(), ensure_ascii=False))
        sys.exit(0)
    if sys.argv[1:2] == ["who"]:
        hits = who_is(" ".join(sys.argv[2:]))
        print(json.dumps([dict({k: p.get(k) for k in ("name", "aliases", "phones", "emails", "confirmations", "confirmed_by")},
                               **({"warning": identity_warning(p)} if identity_warning(p) else {})) for p in hits]
                         + ([{"warning": f"⚠️ השם מתאים ל-{len(hits)} אנשים — לברר למי הכוונה"}] if len(hits) > 1 else []),
                         ensure_ascii=False, indent=1))
        sys.exit(0)
    if sys.argv[1:2] == ["alias-remove"]:
        print(json.dumps(alias_remove(sys.argv[2], " ".join(sys.argv[3:])), ensure_ascii=False))
        sys.exit(0)
    if sys.argv[1:2] == ["alias-add"]:
        print(json.dumps(alias_add(sys.argv[2], *sys.argv[3:]), ensure_ascii=False))
        sys.exit(0)
    if sys.argv[1:2] == ["learn"]:
        print(json.dumps(learn_text(" ".join(sys.argv[2:])), ensure_ascii=False))
        sys.exit(0)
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
