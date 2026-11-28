"""Full Google control for the bridge (owner 28.11: "הפעל בחשבון המייל שלי את כלל השליטה על הכל בגוגל"): Drive, Docs, Sheets, Slides, Tasks, Contacts, Calendar and
Gmail through ONE generic caller on the mailbox's own OAuth token (the same secrets/gmail-<account>.json that tools/gmail.py uses).

    python tools/pyenv.py run tools/google_api.py auth personal            widen the token to every scope below (the owner approves once in the browser)
    python tools/pyenv.py run tools/google_api.py scopes personal          what the token may do
    python tools/pyenv.py run tools/google_api.py call personal drive v3 files.list '{"pageSize": 5, "fields": "files(id,name)"}'
    python tools/pyenv.py run tools/google_api.py call personal sheets v4 spreadsheets.values.get '{"spreadsheetId": "...", "range": "A1:C5"}'
    python tools/pyenv.py run tools/google_api.py call personal people v1 people.connections.list '{"resourceName": "people/me", "personFields": "names,phoneNumbers"}'

A call is `<service> <version> <resource.path.method> <json params>`; the method is looked up on the discovery client, so every method of every enabled API works.
Guards (the owner's rules): a method that deletes or sends is refused here — mail is sent only by tools/gmail.py send_draft after the owner answers the WhatsApp card,
and nothing is deleted ("לא מוחקים": move to the recycle). Reading, creating and updating are open.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmail  # noqa: E402  (client_path, token_path)

SCOPES = ["https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.send", "https://www.googleapis.com/auth/calendar",
          "https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/documents", "https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/presentations", "https://www.googleapis.com/auth/tasks", "https://www.googleapis.com/auth/contacts"]
REFUSED = {"delete", "emptytrash", "batchdelete", "send", "deletepermanently", "removeall"}


def guard(path):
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


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "auth":
        auth(a[1])
    elif a[0] == "scopes":
        print(json.dumps(sorted(s.rsplit("/", 1)[-1] for s in (creds_of(a[1]).scopes or [])), ensure_ascii=False))
    elif a[0] == "call":
        call(a[1], a[2], a[3], a[4], json.loads(a[5]) if len(a) > 5 else {})
    else:
        print(__doc__)
