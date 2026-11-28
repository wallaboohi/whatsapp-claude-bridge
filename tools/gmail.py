"""Gmail for the bridge (owner 10.11): read, search and drafts in the owner's mailboxes — personal and work — through the
Gmail API. Nothing is ever sent from here: a draft is created and the owner sends it (same rule as WhatsApp drafts).

One OAuth client (Desktop app) from the owner's Google Cloud project, saved as secrets/gmail-client.json; one token per
mailbox in secrets/gmail-<account>.json (local only, never committed).

Usage (from the tool root):
  uv run -q --no-project --with google-auth-oauthlib --with google-api-python-client python -I -X utf8 tools/gmail.py <cmd>
    auth <account>                       sign in once in the browser (account = personal / work / any name)
    accounts                             mailboxes connected on this PC
    search <account> "<gmail query>" [N] e.g. "from:buyme newer_than:1y" -> id, date, from, subject
    read <account> <message_id>          headers + plain text body
    attachments <account> <message_id> <out_dir>
    draft <account> <to> <subject> <utf8 body file>   creates a draft (not sent)
    send_draft <account> <draft_id>      sends a draft — only after the owner approved it (same rule as WhatsApp drafts)
    events <account> [days] [query]      Google Calendar: events of every calendar from now on (default 7 days) -> JSON lines
    add_event <account> <title> <start> <end> [description]   start/end: YYYY-MM-DDTHH:MM (Israel time) or YYYY-MM-DD (all day)
    trash_propose <account> <id> [id...] records a "move to trash" proposal; the bridge posts a WhatsApp card (owner answers 'מחק')
    trash <account> <id> [id...]         moves to Gmail's trash (30 days to restore) — only after the owner answered the card
    untrash <account> <id> [id...]       restores from the trash
    archive <account> "<gmail query>" [N] removes matching mail from the inbox (not deleted; default up to 500)
    watch <account> <after_epoch>        important new inbox mail since that time (Gmail's own importance, no promotions) -> JSON lines
    markread <account> "<query>" [N]     marks matching mail read (e.g. "is:unread older_than:30d")
    spam <account> [days]                what fell into spam lately (id, sender address) ; unspam <account> <id...> back to the inbox

    profile <account>                    the mailbox's address; exit 3 + "DISCONNECTED" when Google no longer accepts the sign-in

Every mailbox works the same (owner 28.11: "כל מה שאנחנו יוצרים צריך להיות רלוונטי לכולם, עם חלוקה של מה מאיזה מייל"):
  search all ...                       every connected mailbox, each result tagged with its "account"
  read / attachments / trash_propose with account "" find the mailbox that holds the message by itself
  a new mailbox = `gmail.py auth <name>` on the PC that runs the agent (+ gmail-client-<name>.json when it is another Google project)
account "" / auto for the rest = "work" when that mailbox is connected on this PC, else "personal" (yakirb@4-mine.com = work).
A sign-in Google refuses (revoked / expired) exits 3 with "DISCONNECTED" — the agent alerts the owner (mail_watch).
"""
import base64
import email.utils
import json
import os
import sys
from email.mime.text import MIMEText

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.join(ROOT, "secrets")
CLIENT = os.path.join(SECRETS, "gmail-client.json")
# owner 28.11: sending too ("צריכה להיות הרשאה גם לשליחת מיילים") — but only a draft the owner approved (send_draft), never free text;
# and Google Calendar on the same sign-in
SCOPES = ["https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/calendar"]


def ensure_deps():
    """owner 28.11: the tool installs its own dependencies through uv (like gsheet.py), so a plain `python tools/gmail.py` works in any PC
    without anyone remembering --with flags."""
    try:
        import google.oauth2.credentials  # noqa: F401
        import googleapiclient.discovery  # noqa: F401
        import google_auth_oauthlib.flow  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("GMAIL_BOOTSTRAPPED"):
        return
    import subprocess
    os.environ["GMAIL_BOOTSTRAPPED"] = "1"
    cmd = ["uv", "run", "-q", "--no-project", "--with", "google-auth-oauthlib", "--with", "google-api-python-client",
           "python", "-I", "-X", "utf8", os.path.abspath(sys.argv[0])] + sys.argv[1:]
    sys.exit(subprocess.call(cmd))


ensure_deps()


def client_path(account):
    """owner 28.11: one OAuth client per mailbox (work and personal are different Google projects):
    secrets/gmail-client-<account>.json, falling back to the shared gmail-client.json."""
    own = os.path.join(SECRETS, f"gmail-client-{account}.json")
    return own if os.path.exists(own) else CLIENT


def token_path(account):
    return os.path.join(SECRETS, f"gmail-{account}.json")


def resolve(account):
    """owner 28.11: "" / auto -> the work mailbox when it is connected on this PC, else personal."""
    if account and account not in ("auto", "default"):
        return account
    return "work" if os.path.exists(token_path("work")) else "personal"


def connected():
    """Every mailbox signed in on this PC (secrets/gmail-<name>.json, not the OAuth client files)."""
    if not os.path.isdir(SECRETS):
        return []
    return sorted(f[6:-5] for f in os.listdir(SECRETS) if f.startswith("gmail-") and f.endswith(".json") and not f.startswith("gmail-client"))


def locate(ids):
    """{account: [ids]} - which connected mailbox holds each message id (owner 28.11: no mix-ups between mailboxes)."""
    out, left = {}, list(ids)
    for acc in connected():
        if not left:
            break
        try:
            svc = service(acc)
        except SystemExit:
            continue
        for i in list(left):
            try:
                svc.users().messages().get(userId="me", id=i, format="minimal").execute()
            except Exception:
                continue
            out.setdefault(acc, []).append(i)
            left.remove(i)
    if left:
        sys.exit(f"not found in any connected mailbox: {' '.join(left)}")
    return out


def service(account):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    p = token_path(account)
    if not os.path.exists(p):
        sys.exit(f"mailbox '{account}' is not connected on this PC: run `gmail.py auth {account}` first")
    from google.auth.exceptions import RefreshError
    creds = Credentials.from_authorized_user_file(p)  # the scopes the token really has (google_api.py widens them; never narrow on save)
    if not creds.valid and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            # owner 28.11: "אם אחד מהם מתנתק תקפוץ התראה" - revoked / expired sign-in; the agent turns this into an alert
            print(f"DISCONNECTED: mailbox '{account}' - Google refused the sign-in ({str(e)[:120]}). Reconnect: gmail.py auth {account}",
                  file=sys.stderr)
            sys.exit(3)
        open(p, "w", encoding="utf-8").write(creds.to_json())
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def auth(account):
    from google_auth_oauthlib.flow import InstalledAppFlow
    cp = client_path(account)
    if not os.path.exists(cp):
        sys.exit(f"missing {cp}: download the OAuth client (Desktop app) JSON from Google Cloud and save it there")
    os.makedirs(SECRETS, exist_ok=True)
    creds = InstalledAppFlow.from_client_secrets_file(cp, SCOPES).run_local_server(port=0, open_browser=True)
    open(token_path(account), "w", encoding="utf-8").write(creds.to_json())
    prof = service(account).users().getProfile(userId="me").execute()
    print(json.dumps({"account": account, "email": prof.get("emailAddress"), "messages": prof.get("messagesTotal")}, ensure_ascii=False))


def header(msg, name):
    return next((h["value"] for h in msg.get("payload", {}).get("headers", []) if h["name"].lower() == name.lower()), "")


def body_text(part):
    if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", "replace")
    for p in part.get("parts", []) or []:
        t = body_text(p)
        if t:
            return t
    return ""


AGENT_DB = os.path.join(ROOT, "agent", "agent.db")


def record_draft(account, draft_id, to, subject, body):
    """Owner 28.11 ("כרטיס אישור בווצאפ למייל"): the bridge posts a card for every mail draft; the owner answers it "שלח" / "בטל"."""
    import sqlite3
    import datetime as dt
    db = sqlite3.connect(AGENT_DB, timeout=30)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS mail_drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT, draft_id TEXT, recipient TEXT, "
                   "subject TEXT, body TEXT, status TEXT DEFAULT 'new', card_mid TEXT, created TEXT, decided TEXT)")
        cur = db.execute("INSERT INTO mail_drafts (account, draft_id, recipient, subject, body, created) VALUES (?,?,?,?,?,?)",
                         (account, draft_id, to, subject, body, dt.datetime.now().isoformat(timespec="seconds")))
        db.commit()
        return cur.lastrowid
    finally:
        db.close()


MAIL_TRASH_DDL = ("CREATE TABLE IF NOT EXISTS mail_trash (id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT, ids TEXT, listing TEXT, "
                  "status TEXT DEFAULT 'new', card_mid TEXT, created TEXT, decided TEXT)")


def record_trash(account, ids, listing):
    """Owner 28.11 ("מחיקה לפח + כרטיס אישור"): the bridge posts a card; only the owner's 'מחק' moves the mail to the trash."""
    import sqlite3
    import datetime as dt
    db = sqlite3.connect(AGENT_DB, timeout=30)
    try:
        db.execute(MAIL_TRASH_DDL)
        cur = db.execute("INSERT INTO mail_trash (account, ids, listing, created) VALUES (?,?,?,?)",
                         (account, json.dumps(ids), listing, dt.datetime.now().isoformat(timespec="seconds")))
        db.commit()
        return cur.lastrowid
    finally:
        db.close()


def short_from(v):
    name, addr = email.utils.parseaddr(v or "")
    return name or addr or v


def list_ids(svc, q, n):
    ids, token = [], None
    while len(ids) < n:
        r = svc.users().messages().list(userId="me", q=q, maxResults=min(500, n - len(ids)), pageToken=token).execute()
        ids += [m["id"] for m in r.get("messages", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    return ids


def meta_many(svc, ids, headers):
    """{id: metadata} in batches of 50 (one HTTP round trip each) — hundreds of mails in seconds, not minutes."""
    out = {}

    def cb(rid, resp, exc):
        if exc is None:
            out[rid] = resp
    for k in range(0, len(ids), 50):
        b = svc.new_batch_http_request(callback=cb)
        for i in ids[k:k + 50]:
            b.add(svc.users().messages().get(userId="me", id=i, format="metadata", metadataHeaders=headers), request_id=i)
        b.execute()
    return out


def unsub_ways(m):
    """List-Unsubscribe (RFC 2369) + List-Unsubscribe-Post (RFC 8058 one-click) -> {"one_click": url|None, "mailto": addr|None, "url": url|None}."""
    raw = header(m, "List-Unsubscribe")
    parts = [p.strip().strip("<>").strip() for p in raw.split(",") if p.strip()]
    https = next((p for p in parts if p.lower().startswith("https://")), None)
    mailto = next((p for p in parts if p.lower().startswith("mailto:")), None)
    one = https if https and "one-click" in header(m, "List-Unsubscribe-Post").lower() else None
    return {"one_click": one, "mailto": mailto, "url": https}


def newsletters(svc, days, least):
    """Owner 28.11 (suggestion 1, accepted): senders of mailing-list mail in the last <days> days, how many and how many never opened
    -> JSON lines, most first. Only senders with a List-Unsubscribe header (real mailing lists, never people)."""
    ids = list_ids(svc, f"newer_than:{days}d -in:sent -in:chats -in:trash", 1500)
    agg = {}
    for m in meta_many(svc, ids, ["From", "Subject", "List-Unsubscribe", "List-Unsubscribe-Post"]).values():
        if not header(m, "List-Unsubscribe"):
            continue
        name, addr = email.utils.parseaddr(header(m, "From"))
        addr = (addr or "").lower()
        if not addr:
            continue
        g = agg.setdefault(addr, {"sender": addr, "name": name or addr, "count": 0, "unread": 0, "subject": header(m, "Subject")[:80],
                                  "ways": unsub_ways(m)})
        g["count"] += 1
        g["unread"] += "UNREAD" in (m.get("labelIds") or [])
    for g in sorted(agg.values(), key=lambda g: (-g["count"], g["sender"])):
        if g["count"] >= least:
            w = g.pop("ways")
            g["how"] = "one_click" if w["one_click"] else "mailto" if w["mailto"] else "link" if w["url"] else "none"
            print(json.dumps(g, ensure_ascii=False))


def unsubscribe(svc, sender):
    """Owner 28.11: unsubscribe from one sender, only after the owner chose it on the WhatsApp card. One-click POST (RFC 8058, what Gmail's
    own button does) when offered; else the list's mailto (a short "unsubscribe" mail from this mailbox); else the link is returned
    for the owner to open — no page is ever browsed from here."""
    import urllib.request
    ids = list_ids(svc, f"from:{sender}", 10)
    m = next((x for x in meta_many(svc, ids, ["List-Unsubscribe", "List-Unsubscribe-Post"]).values() if header(x, "List-Unsubscribe")), None)
    if not m:
        print(json.dumps({"sender": sender, "method": "none", "ok": False}))
        return
    w = unsub_ways(m)
    if w["one_click"]:
        req = urllib.request.Request(w["one_click"], data=b"List-Unsubscribe=One-Click", method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "mail-client"})
        try:
            code = urllib.request.urlopen(req, timeout=25).status
        except Exception as e:
            code = getattr(e, "code", None) or str(e)[:80]
        print(json.dumps({"sender": sender, "method": "one_click", "ok": code in (200, 201, 202, 204), "status": code}))
        return
    if w["mailto"]:
        import urllib.parse
        target, _, qs = w["mailto"][7:].partition("?")
        params = urllib.parse.parse_qs(qs)
        msg = MIMEText((params.get("body") or ["unsubscribe"])[0], "plain", "utf-8")
        msg["To"], msg["Subject"] = urllib.parse.unquote(target), (params.get("subject") or ["unsubscribe"])[0]
        svc.users().messages().send(userId="me", body={"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}).execute()
        print(json.dumps({"sender": sender, "method": "mailto", "ok": True, "to": msg["To"]}))
        return
    print(json.dumps({"sender": sender, "method": "link", "ok": False, "url": w["url"]}))


def label_id(svc, name):
    for lab in svc.users().labels().list(userId="me").execute().get("labels", []):
        if lab["name"] == name:
            return lab["id"]
    return svc.users().labels().create(userId="me", body={"name": name, "labelListVisibility": "labelShow",
                                                           "messageListVisibility": "show"}).execute()["id"]


INVOICE_Q = ('subject:(חשבונית OR "חשבונית מס" OR קבלה OR "קבלה מס" OR invoice OR receipt OR "tax invoice") '
             'OR filename:(חשבונית OR invoice OR receipt OR קבלה)')
INVOICE_LABEL = "חשבוניות"


def invoices(svc, account, folder, n):
    """Owner 28.11 (suggestion 3, accepted): invoices and receipts get the label "חשבוניות" and their files are saved to
    <folder>/<YYYY-MM>/<date>_<sender>_<file>. The label is the "done" mark, so every mail is handled once, on any PC."""
    import datetime as dt
    import re
    lid = label_id(svc, INVOICE_LABEL)
    ids = list_ids(svc, f'({INVOICE_Q}) -label:"{INVOICE_LABEL}" -in:sent -in:trash', n)
    saved = 0
    for i in ids:
        m = svc.users().messages().get(userId="me", id=i, format="full").execute()
        when = dt.datetime.fromtimestamp(int(m.get("internalDate", 0)) / 1000)
        who = re.sub(r'[\\/:*?"<>|\s]+', "_", short_from(header(m, "From")))[:30]
        stack = [m.get("payload", {})]
        while stack:
            p = stack.pop()
            stack.extend(p.get("parts", []) or [])
            aid, fn = p.get("body", {}).get("attachmentId"), p.get("filename") or ""
            if not aid or not fn.lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".xlsx", ".xls", ".docx", ".doc", ".zip")):
                continue
            d = os.path.join(folder, when.strftime("%Y-%m"))
            os.makedirs(d, exist_ok=True)
            data = svc.users().messages().attachments().get(userId="me", messageId=i, id=aid).execute()["data"]
            safe = re.sub(r'[\\/:*?"<>|]+', "_", os.path.basename(fn))
            out = os.path.join(d, f"{when:%Y-%m-%d}_{who}_{safe}")
            if not os.path.exists(out):
                open(out, "wb").write(base64.urlsafe_b64decode(data))
                saved += 1
                # the mail around the file, for the invoice index (tools/invoice_index.py): who sent it, the subject, which mailbox
                with open(os.path.join(folder, "_mail_index.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"file": out, "account": account, "id": i, "date": when.isoformat(timespec="seconds"),
                                        "from": header(m, "From"), "subject": header(m, "Subject")}, ensure_ascii=False) + "\n")
        # owner 28.11: "תעביר אליה תמיד חשבוניות" — the label is the folder; the mail leaves the inbox (moved, never deleted)
        svc.users().messages().modify(userId="me", id=i, body={"addLabelIds": [lid], "removeLabelIds": ["INBOX"]}).execute()
    moved = list_ids(svc, f'label:"{INVOICE_LABEL}" in:inbox', 1000)  # labelled earlier (or by hand) and still in the inbox
    for k in range(0, len(moved), 1000):
        svc.users().messages().batchModify(userId="me", body={"ids": moved[k:k + 1000], "removeLabelIds": ["INBOX"]}).execute()
    print(json.dumps({"account": account, "invoices": len(ids), "files": saved, "moved": len(ids) + len(moved), "folder": folder},
                     ensure_ascii=False))


def calendar(a):
    """Owner 28.11: Google Calendar on the same sign-in as the mail."""
    import datetime as dt
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    cal = build("calendar", "v3", credentials=Credentials.from_authorized_user_file(token_path(a[1])), cache_discovery=False)
    tz = "Asia/Jerusalem"
    if a[0] == "events":
        days = int(a[2]) if len(a) > 2 and a[2].isdigit() else 7
        q = a[3] if len(a) > 3 else None
        now = dt.datetime.now(dt.timezone.utc)
        for c in cal.calendarList().list().execute().get("items", []):
            items = cal.events().list(calendarId=c["id"], timeMin=now.isoformat(), timeMax=(now + dt.timedelta(days=days)).isoformat(),
                                      singleEvents=True, orderBy="startTime", q=q, maxResults=100).execute().get("items", [])
            for e in items:
                print(json.dumps({"calendar": c.get("summary"), "start": (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date"),
                                  "end": (e.get("end") or {}).get("dateTime") or (e.get("end") or {}).get("date"), "title": e.get("summary"),
                                  "where": e.get("location"), "id": e.get("id")}, ensure_ascii=False))
        return
    def when(s):
        return {"date": s} if len(s) == 10 else {"dateTime": s + (":00" if len(s) == 16 else ""), "timeZone": tz}
    body = {"summary": a[2], "start": when(a[3]), "end": when(a[4]), "description": a[5] if len(a) > 5 else ""}
    e = cal.events().insert(calendarId="primary", body=body).execute()
    print(json.dumps({"id": e.get("id"), "link": e.get("htmlLink"), "note": "added to the primary calendar"}, ensure_ascii=False))


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = a[0]
    if cmd == "auth":
        return auth(a[1])
    if cmd == "accounts":
        names = sorted(f[6:-5] for f in os.listdir(SECRETS) if f.startswith("gmail-") and f.endswith(".json") and not f.startswith("gmail-client")) if os.path.isdir(SECRETS) else []
        print(json.dumps({"client": os.path.exists(CLIENT), "clients": sorted(f[13:-5] for f in os.listdir(SECRETS) if f.startswith("gmail-client-") and f.endswith(".json")) if os.path.isdir(SECRETS) else [], "accounts": names}, ensure_ascii=False))
        return
    if len(a) < 2:
        sys.exit("missing <account>")
    if cmd == "search" and a[1] == "all":
        n = int(a[3]) if len(a) > 3 else 20
        for acc in connected():
            try:
                svc = service(acc)
            except SystemExit as e:
                print(json.dumps({"account": acc, "error": "disconnected" if e.code == 3 else str(e.code)}, ensure_ascii=False))
                continue
            for m in svc.users().messages().list(userId="me", q=a[2], maxResults=n).execute().get("messages", []):
                full = svc.users().messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
                print(json.dumps({"account": acc, "id": m["id"], "date": header(full, "Date"), "from": header(full, "From"),
                                  "subject": header(full, "Subject")}, ensure_ascii=False))
        return
    if cmd == "archive" and a[1] == "all":
        for acc in connected():
            sys.argv = [sys.argv[0], "archive", acc, *a[2:]]
            try:
                main()
            except SystemExit as e:
                print(json.dumps({"account": acc, "error": "disconnected" if e.code == 3 else str(e.code)}, ensure_ascii=False))
        return
    if cmd == "trash_propose" and a[1] in ("", "auto"):
        for acc, ids in locate([i for i in a[2:] if i.strip()][:100]).items():
            sys.argv = [sys.argv[0], "trash_propose", acc, *ids]
            main()
        return
    if cmd in ("read", "attachments") and a[1] in ("", "auto") and len(a) > 2:
        a[1] = next(iter(locate([a[2]])))
    a[1] = resolve(a[1])
    svc = service(a[1])
    if cmd == "profile":
        prof = svc.users().getProfile(userId="me").execute()
        print(json.dumps({"account": a[1], "email": prof.get("emailAddress"), "messages": prof.get("messagesTotal")}, ensure_ascii=False))
        return
    if cmd == "search":
        n = int(a[3]) if len(a) > 3 else 20
        ids = svc.users().messages().list(userId="me", q=a[2], maxResults=n).execute().get("messages", [])
        for m in ids:
            full = svc.users().messages().get(userId="me", id=m["id"], format="metadata",
                                              metadataHeaders=["From", "Subject", "Date"]).execute()
            print(json.dumps({"id": m["id"], "date": header(full, "Date"), "from": header(full, "From"),
                              "subject": header(full, "Subject")}, ensure_ascii=False))
    elif cmd == "read":
        m = svc.users().messages().get(userId="me", id=a[2], format="full").execute()
        print(f"From: {header(m, 'From')}\nTo: {header(m, 'To')}\nDate: {header(m, 'Date')}\nSubject: {header(m, 'Subject')}\n")
        print(body_text(m.get("payload", {})) or m.get("snippet", ""))
    elif cmd == "attachments":
        m = svc.users().messages().get(userId="me", id=a[2], format="full").execute()
        os.makedirs(a[3], exist_ok=True)
        stack = [m.get("payload", {})]
        while stack:
            p = stack.pop()
            stack.extend(p.get("parts", []) or [])
            aid = p.get("body", {}).get("attachmentId")
            if aid and p.get("filename"):
                data = svc.users().messages().attachments().get(userId="me", messageId=a[2], id=aid).execute()["data"]
                out = os.path.join(a[3], os.path.basename(p["filename"]))
                open(out, "wb").write(base64.urlsafe_b64decode(data))
                print(out)
    elif cmd == "draft":
        body = open(a[4], encoding="utf-8").read()
        msg = MIMEText(body, "plain", "utf-8")
        msg["To"], msg["Subject"], msg["Date"] = a[2], a[3], email.utils.formatdate(localtime=True)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        d = svc.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
        n = record_draft(a[1], d["id"], a[2], a[3], body)
        print(json.dumps({"draft_id": d["id"], "card": n, "note": "draft only — not sent. The bridge posts an approval card in WhatsApp; "
                                                                   "it is sent only when Yakir answers the card 'שלח'."}, ensure_ascii=False))
    elif cmd in ("events", "add_event"):
        return calendar(a)
    elif cmd == "send_draft":
        sent = svc.users().drafts().send(userId="me", body={"id": a[2]}).execute()
        print(json.dumps({"sent_id": sent.get("id"), "thread": sent.get("threadId")}))
    elif cmd == "trash_propose":
        ids = [i for i in a[2:] if i.strip()][:100]
        if not ids:
            sys.exit("no message ids")
        lines = []
        for i in ids:
            m = svc.users().messages().get(userId="me", id=i, format="metadata", metadataHeaders=["From", "Subject"]).execute()
            mb = (m.get("sizeEstimate") or 0) / 1048576
            lines.append(f"• {short_from(header(m, 'From'))[:40]} — {header(m, 'Subject')[:80]}" + (f" ({mb:.1f}MB)" if mb >= 1 else ""))
        n = record_trash(a[1], ids, "\n".join(lines))
        print(json.dumps({"account": a[1], "card": n, "count": len(ids), "note": "nothing deleted yet. The bridge posts a WhatsApp card; the mail moves to "
                                                                 "the trash only when Yakir answers it 'מחק'."}, ensure_ascii=False))
    elif cmd in ("trash", "untrash"):
        done = []
        for i in a[2:]:
            getattr(svc.users().messages(), cmd)(userId="me", id=i).execute()
            done.append(i)
        print(json.dumps({cmd: len(done)}))
    elif cmd == "archive":
        n = int(a[3]) if len(a) > 3 else 500
        ids, token = [], None
        while len(ids) < n:
            r = svc.users().messages().list(userId="me", q=a[2], maxResults=min(500, n - len(ids)), pageToken=token).execute()
            ids += [m["id"] for m in r.get("messages", [])]
            token = r.get("nextPageToken")
            if not token:
                break
        for k in range(0, len(ids), 1000):
            svc.users().messages().batchModify(userId="me", body={"ids": ids[k:k + 1000], "removeLabelIds": ["INBOX"]}).execute()
        print(json.dumps({"account": a[1], "archived": len(ids), "query": a[2]}, ensure_ascii=False))
    elif cmd == "watch":
        # watch <account> <after_epoch> [important emails, comma separated] — owner 28.11: mail from an important person is always an alert
        print(json.dumps({"email": svc.users().getProfile(userId="me").execute().get("emailAddress")}))  # the agent labels the alerts
        q = (f"in:inbox is:important after:{int(a[2])} -category:promotions -category:social -category:updates -category:forums "
             "-from:me")
        vips = [e.strip().lower() for e in (a[3] if len(a) > 3 else "").split(",") if "@" in e]
        found = {m["id"]: False for m in svc.users().messages().list(userId="me", q=q, maxResults=20).execute().get("messages", [])}
        if vips:
            vq = f"in:inbox after:{int(a[2])} from:(" + " OR ".join(vips[:40]) + ")"
            for m in svc.users().messages().list(userId="me", q=vq, maxResults=20).execute().get("messages", []):
                found[m["id"]] = True
        for mid, vip in found.items():
            full = svc.users().messages().get(userId="me", id=mid, format="metadata",
                                              metadataHeaders=["From", "Subject", "List-Unsubscribe", "Precedence"]).execute()
            # Gmail's "important" also marks newsletters (live 28.11: cloudHQ marketing) — bulk mail is never an alert (unless a VIP sent it)
            frm = header(full, "From").lower()
            if not vip and (header(full, "List-Unsubscribe") or header(full, "Precedence").lower() in ("bulk", "list", "junk")
                            or any(w in frm for w in ("noreply", "no-reply", "donotreply", "do-not-reply", "marketing", "newsletter"))):
                continue
            print(json.dumps({"id": mid, "ts": int(full.get("internalDate", 0)) // 1000, "from": short_from(header(full, "From")),
                              "addr": email.utils.parseaddr(header(full, "From"))[1].lower(), "vip": vip,
                              "subject": header(full, "Subject"), "snippet": full.get("snippet", "")[:300]}, ensure_ascii=False))
    elif cmd == "markread":
        # owner 28.11 (suggestion 5): old unread mail is marked read (nothing moved or deleted)
        ids = list_ids(svc, a[2], int(a[3]) if len(a) > 3 else 5000)
        for k in range(0, len(ids), 1000):
            svc.users().messages().batchModify(userId="me", body={"ids": ids[k:k + 1000], "removeLabelIds": ["UNREAD"]}).execute()
        print(json.dumps({"account": a[1], "marked_read": len(ids)}, ensure_ascii=False))
    elif cmd == "spam":
        # owner 28.11 (suggestion 6): what fell into spam lately, with the sender's address (the agent checks who is known)
        days = int(a[2]) if len(a) > 2 else 3
        for mid in list_ids(svc, f"in:spam newer_than:{days}d", 100):
            full = svc.users().messages().get(userId="me", id=mid, format="metadata", metadataHeaders=["From", "Subject"]).execute()
            print(json.dumps({"id": mid, "addr": email.utils.parseaddr(header(full, "From"))[1].lower(), "from": short_from(header(full, "From")),
                              "subject": header(full, "Subject")}, ensure_ascii=False))
    elif cmd == "unspam":
        for mid in a[2:]:
            svc.users().messages().modify(userId="me", id=mid, body={"removeLabelIds": ["SPAM"], "addLabelIds": ["INBOX"]}).execute()
        print(json.dumps({"account": a[1], "unspammed": len(a) - 2}))
    elif cmd == "newsletters":
        return newsletters(svc, int(a[2]) if len(a) > 2 else 30, int(a[3]) if len(a) > 3 else 3)
    elif cmd == "unsubscribe":
        return unsubscribe(svc, a[2])
    elif cmd == "label":
        n = int(a[4]) if len(a) > 4 else 500
        lid = label_id(svc, a[2])
        ids = list_ids(svc, f'({a[3]}) -label:"{a[2]}"', n)
        for k in range(0, len(ids), 1000):
            svc.users().messages().batchModify(userId="me", body={"ids": ids[k:k + 1000], "addLabelIds": [lid]}).execute()
        print(json.dumps({"account": a[1], "label": a[2], "labelled": len(ids)}, ensure_ascii=False))
    elif cmd == "invoices":
        return invoices(svc, a[1], a[2], int(a[3]) if len(a) > 3 else 50)
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
