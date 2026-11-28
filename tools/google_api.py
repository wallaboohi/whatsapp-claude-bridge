"""Full Google control for the bridge (owner 28.11: "הפעל בחשבון המייל שלי את כלל השליטה על הכל בגוגל"): Drive, Docs, Sheets, Slides, Tasks, Contacts, Calendar and
Gmail through ONE generic caller on the mailbox's own OAuth token (the same secrets/gmail-<account>.json that tools/gmail.py uses).

    python tools/pyenv.py run tools/google_api.py auth personal            widen the token to every scope below (the owner approves once in the browser)
    python tools/pyenv.py run tools/google_api.py export personal "from:x newer_than:30d" [outdir] [limit]   everything, no cap
    python tools/pyenv.py run tools/google_api.py scopes personal          what the token may do
    python tools/pyenv.py run tools/google_api.py call personal drive v3 files.list '{"pageSize": 5, "fields": "files(id,name)"}'
    python tools/pyenv.py run tools/google_api.py call personal sheets v4 spreadsheets.values.get '{"spreadsheetId": "...", "range": "A1:C5"}'
    python tools/pyenv.py run tools/google_api.py call personal people v1 people.connections.list '{"resourceName": "people/me", "personFields": "names,phoneNumbers"}'

A call is `<service> <version> <resource.path.method> <json params>`; the method is looked up on the discovery client, so every method of every enabled API works.
Guards (the owner's rules): for an AI provider (the MCP tool google_api) a method that deletes or sends is refused here — mail is sent only by tools/gmail.py send_draft after the owner answers the WhatsApp card,
and nothing is deleted ("לא מוחקים": move to the recycle). Reading, creating and updating are open, with NO cap on how much is taken out of a mailbox
(`export` pages through everything). The bridge's own code, running something the owner approved (a WhatsApp card), passes `--bridge` and is not limited at all.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmail  # noqa: E402  (client_path, token_path)

SCOPES = ["https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.send", "https://www.googleapis.com/auth/calendar",
          "https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/documents", "https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/presentations", "https://www.googleapis.com/auth/tasks", "https://www.googleapis.com/auth/contacts",
          # owner 28.11 ("הרשאות מירביות לחשבון העבודה, שלא יהיו הגבלות"): mail settings + filters, other contacts and the Workspace
          # directory (who is who in 4M), Forms, Meet recordings/transcripts, the profile address
          "https://www.googleapis.com/auth/gmail.settings.basic", "https://www.googleapis.com/auth/contacts.other.readonly",
          "https://www.googleapis.com/auth/directory.readonly", "https://www.googleapis.com/auth/forms.body",
          "https://www.googleapis.com/auth/forms.responses.readonly", "https://www.googleapis.com/auth/meetings.space.readonly",
          "https://www.googleapis.com/auth/drive.activity.readonly", "https://www.googleapis.com/auth/userinfo.email", "openid"]
REFUSED = {"delete", "emptytrash", "batchdelete", "send", "deletepermanently", "removeall"}


def guard(path):
    if "--bridge" in sys.argv:  # owner 28.11: the bridge itself (approved action) is never limited by this guard
        return
    last = path.split(".")[-1].lower()
    if last in REFUSED or last.startswith("delete"):
        sys.exit(f"refused: '{path}' deletes or sends. Mail is sent only by gmail.py send_draft after the owner's WhatsApp approval; nothing is deleted (move to the recycle).")


def creds_of(account):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    p = gmail.token_path(account)
    if not os.path.exists(p):
        sys.exit(f"mailbox '{account}' is not connected: run `google_api.py auth {account}`")
    c = Credentials.from_authorized_user_file(p)  # the scopes the token really has
    if not c.valid and c.refresh_token:
        c.refresh(Request())
        open(p, "w", encoding="utf-8").write(c.to_json())
    return c


def auth(account, port=8873):
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(gmail.client_path(account), SCOPES)
    creds = flow.run_local_server(port=port, open_browser=False, authorization_prompt_message="OPEN THIS URL: {url}\n", prompt="consent")
    open(gmail.token_path(account), "w", encoding="utf-8").write(creds.to_json())
    print(json.dumps({"account": account, "scopes": sorted(s.rsplit("/", 1)[-1] for s in (creds.scopes or []))}, ensure_ascii=False))


def call(account, service, version, path, params):
    from googleapiclient.discovery import build
    guard(path)
    svc = build(service, version, credentials=creds_of(account), cache_discovery=False)
    obj = svc
    parts = path.split(".")
    for p in parts[:-1]:
        obj = getattr(obj, p)()
    res = getattr(obj, parts[-1])(**params).execute()
    print(json.dumps(res, ensure_ascii=False)[:60000])


def export(account, query, outdir="", limit=0):
    """Takes messages OUT of a mailbox without a cap: every page of the search, each message in full (json) plus a plain-text copy; attachments are listed.
    outdir default: Y:/YB-bridge-memory/mail-export/<account>/<date>. limit 0 = everything."""
    import datetime as dt
    from googleapiclient.discovery import build
    out = outdir or f"Y:/YB-bridge-memory/mail-export/{account}/{dt.date.today().isoformat()}"
    os.makedirs(out, exist_ok=True)
    svc = build("gmail", "v1", credentials=creds_of(account), cache_discovery=False)
    n, page = 0, None
    while True:
        res = svc.users().messages().list(userId="me", q=query, maxResults=500, pageToken=page).execute()
        for m in res.get("messages", []):
            full = svc.users().messages().get(userId="me", id=m["id"], format="full").execute()
            open(f"{out}/{m['id']}.json", "w", encoding="utf-8").write(json.dumps(full, ensure_ascii=False))
            hd = {h["name"].lower(): h["value"] for h in full.get("payload", {}).get("headers", [])}
            head = [f"{k}: {hd.get(k.lower(), '')}" for k in ("From", "To", "Date", "Subject")]
            open(f"{out}/{m['id']}.txt", "w", encoding="utf-8").write("\n".join(head) + "\n\n" + gmail.body_text(full.get("payload", {})) + "\n")
            n += 1
            if limit and n >= limit:
                return {"exported": n, "dir": out}
        page = res.get("nextPageToken")
        if not page:
            break
    return {"exported": n, "dir": out}


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--bridge"]
    if not a:
        print(__doc__)
    elif a[0] == "auth":
        auth(a[1])
    elif a[0] == "scopes":
        print(json.dumps(sorted(s.rsplit("/", 1)[-1] for s in (creds_of(a[1]).scopes or [])), ensure_ascii=False))
    elif a[0] == "export":
        print(json.dumps(export(a[1], a[2], a[3] if len(a) > 3 else "", int(a[4]) if len(a) > 4 else 0), ensure_ascii=False))
    elif a[0] == "call":
        call(a[1], a[2], a[3], a[4], json.loads(a[5]) if len(a) > 5 else {})
    else:
        print(__doc__)
