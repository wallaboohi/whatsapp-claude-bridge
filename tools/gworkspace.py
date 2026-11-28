"""Tasks, calendar, Drive and monthly expenses across every connected Google account (owner 28.11: "החל וחבר משימות, יומן, דרייב והוצאות").

Every account the bridge holds (secrets/gmail-<name>.json: work = yakirb@4-mine.com, personal = wallaboohi@gmail.com, ...) is used
the same way and every result says which account it came from. Runs on the account's own token (tools/google_api.py creds).

    python tools/gworkspace.py tasks [account|all]                       open tasks of every list (due, overdue first) -> JSON lines
    python tools/gworkspace.py task-add <account> "<title>" [YYYY-MM-DD] [notes]   a task in the default list ("המשימות שלי")
    python tools/gworkspace.py task-done <account> <task_id> [list_id]
    python tools/gworkspace.py agenda [days] [account|all]               events of every calendar from now (default 1 day) -> JSON lines
    python tools/gworkspace.py drive-search "<words>" [N] [account|all]  Drive by content (Google's full text, incl. scanned PDFs) + name
    python tools/gworkspace.py drive-get <account> <file_id> <out_dir>   downloads (a Google Doc/Sheet/Slide is exported to PDF/XLSX)
    python tools/gworkspace.py expenses [YYYY-MM]                        invoices of that month (default: last month) vs the month before
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmail  # noqa: E402  (ensure_deps, connected)
import google_api  # noqa: E402  (creds_of)

TZ = "Asia/Jerusalem"


def svc(account, name, version):
    from googleapiclient.discovery import build
    return build(name, version, credentials=google_api.creds_of(account), cache_discovery=False)


def accounts(which=""):
    return gmail.connected() if not which or which == "all" else [which]


def out(x):
    print(json.dumps(x, ensure_ascii=False))


def tasks(which=""):
    today = dt.date.today().isoformat()
    rows = []
    for acc in accounts(which):
        try:
            t = svc(acc, "tasks", "v1")
            for tl in t.tasklists().list(maxResults=100).execute().get("items", []):
                for k in t.tasks().list(tasklist=tl["id"], showCompleted=False, maxResults=100).execute().get("items", []):
                    due = (k.get("due") or "")[:10]
                    rows.append({"account": acc, "list": tl.get("title"), "list_id": tl["id"], "id": k["id"], "title": k.get("title"),
                                 "due": due, "overdue": bool(due and due < today), "notes": (k.get("notes") or "")[:200]})
        except Exception as e:  # noqa: BLE001
            out({"account": acc, "error": str(e)[:160]})
    for r in sorted(rows, key=lambda r: (not r["overdue"], r["due"] or "9999", r["title"] or "")):
        out(r)


def task_add(acc, title, due="", notes=""):
    body = {"title": title, "notes": notes}
    if due:
        body["due"] = f"{due}T00:00:00.000Z"
    r = svc(acc, "tasks", "v1").tasks().insert(tasklist="@default", body=body).execute()
    out({"account": acc, "id": r.get("id"), "title": r.get("title"), "due": (r.get("due") or "")[:10]})


def task_done(acc, task_id, list_id="@default"):
    r = svc(acc, "tasks", "v1").tasks().patch(tasklist=list_id, task=task_id, body={"status": "completed"}).execute()
    out({"account": acc, "id": r.get("id"), "status": r.get("status")})


def agenda(days=1, which=""):
    now = dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(days=days)
    rows = []
    for acc in accounts(which):
        try:
            cal = svc(acc, "calendar", "v3")
            for c in cal.calendarList().list().execute().get("items", []):
                if c.get("id", "").endswith("#holiday@group.v.calendar.google.com") or "holiday" in c.get("id", ""):
                    continue  # the holiday calendars are not the owner's events
                for e in cal.events().list(calendarId=c["id"], timeMin=now.isoformat(), timeMax=end.isoformat(), singleEvents=True,
                                           orderBy="startTime", maxResults=100).execute().get("items", []):
                    if e.get("status") == "cancelled":
                        continue
                    st = (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date")
                    rows.append({"account": acc, "calendar": c.get("summary"), "id": e.get("id"), "start": st,
                                 "end": (e.get("end") or {}).get("dateTime") or (e.get("end") or {}).get("date"),
                                 "all_day": "dateTime" not in (e.get("start") or {}), "title": e.get("summary") or "(ללא כותרת)",
                                 "where": e.get("location") or "", "link": e.get("hangoutLink") or "",
                                 "attendees": [a.get("email") for a in e.get("attendees") or [] if not a.get("self")][:20]})
        except Exception as e:  # noqa: BLE001
            out({"account": acc, "error": str(e)[:160]})
    seen = set()
    for r in sorted(rows, key=lambda r: r["start"] or ""):
        k = (r["title"], r["start"])  # the same meeting in two calendars is one line
        if k in seen:
            continue
        seen.add(k)
        out(r)


def drive_search(q, n=15, which=""):
    words = [w.replace("'", "\\'") for w in q.split() if w.strip()]
    if not words:
        return
    cond = " and ".join(f"(fullText contains '{w}' or name contains '{w}')" for w in words)
    for acc in accounts(which):
        try:
            r = svc(acc, "drive", "v3").files().list(q=f"{cond} and trashed = false", pageSize=min(int(n), 50), orderBy="modifiedTime desc",
                                                     fields="files(id,name,mimeType,modifiedTime,webViewLink,owners(displayName),size)",
                                                     includeItemsFromAllDrives=True, supportsAllDrives=True, corpora="allDrives" if acc == "work" else "user").execute()
            for f in r.get("files", []):
                out({"account": acc, "id": f["id"], "name": f["name"], "type": f.get("mimeType", "").rsplit(".", 1)[-1],
                     "modified": (f.get("modifiedTime") or "")[:10], "link": f.get("webViewLink"),
                     "owner": ((f.get("owners") or [{}])[0].get("displayName") or "")})
        except Exception as e:  # noqa: BLE001
            out({"account": acc, "error": str(e)[:160]})


EXPORT = {"document": ("application/pdf", ".pdf"), "spreadsheet": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
          "presentation": ("application/pdf", ".pdf"), "drawing": ("application/pdf", ".pdf")}


def drive_get(acc, file_id, out_dir):
    import io
    import re
    from googleapiclient.http import MediaIoBaseDownload
    d = svc(acc, "drive", "v3")
    meta = d.files().get(fileId=file_id, fields="name,mimeType", supportsAllDrives=True).execute()
    kind = meta["mimeType"].rsplit(".", 1)[-1]
    name = re.sub(r'[\\/:*?"<>|]+', "_", meta["name"])
    if meta["mimeType"].startswith("application/vnd.google-apps."):
        mime, ext = EXPORT.get(kind, ("application/pdf", ".pdf"))
        req, name = d.files().export_media(fileId=file_id, mimeType=mime), name + ext
    else:
        req = d.files().get_media(fileId=file_id, supportsAllDrives=True)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with io.FileIO(path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
    out({"account": acc, "file": path})


def expenses(month=""):
    """Invoices of a month (tools/invoice_index.py summary) per vendor, against the month before."""
    import subprocess
    if not month:
        first = dt.date.today().replace(day=1)
        month = (first - dt.timedelta(days=1)).strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    prev = f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"

    def inv(*args):
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(os.path.dirname(os.path.abspath(__file__)), "invoice_index.py"), *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        rows = []
        for line in r.stdout.splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        return rows
    cur, before = inv("summary", "--month", month), inv("summary", "--month", prev)
    pays = inv("payments", "--month", month)
    tot = lambda rows, cur_="ILS": round(sum(r["total"] or 0 for r in rows if (r.get("currency") or "ILS") == cur_), 2)  # noqa: E731
    pv = {(r["vendor"], r.get("currency") or "ILS"): r["total"] for r in before}
    vendors = []
    for r in cur:
        key = (r["vendor"], r.get("currency") or "ILS")
        mine = [p for p in pays if p["vendor"] == r["vendor"] and (p.get("currency") or "ILS") == key[1]]
        warn = []
        # owner 28.11 ("איך נדאג שלא תתבלבל?"): every total with its payments and the reasons to check it
        if len(mine) > 1:
            warn.append(f"{len(mine)} תשלומים לאותו ספק בחודש — לבדוק שאין כפילות")
        p0 = pv.get(key)
        if p0 and r["total"] and abs(r["total"] - p0) / p0 > 0.5:
            warn.append(f"שינוי חריג מול {prev} ({p0:,.0f} -> {r['total']:,.0f})")
        for p in mine:
            if not p.get("certain"):
                warn.append(f"קריאה לא ודאית ({', '.join(p.get('why') or [])}) ב-{p.get('date')}")
        vendors.append(dict(r, previous=p0, payments=[{k: p.get(k) for k in ("date", "total", "number", "files", "certain")} for p in mine],
                            warnings=warn))
    out({"month": month, "previous": prev, "total_ils": tot(cur), "previous_total_ils": tot(before), "vendors": vendors,
         "note": "סכומים מהחשבוניות שהגיעו למייל בלבד; חיובים בלי חשבונית במייל לא נכללים"})


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    c = a[0]
    if c == "tasks":
        return tasks(a[1] if len(a) > 1 else "")
    if c == "task-add":
        return task_add(gmail.resolve(a[1]), a[2], a[3] if len(a) > 3 else "", a[4] if len(a) > 4 else "")
    if c == "task-done":
        return task_done(gmail.resolve(a[1]), a[2], a[3] if len(a) > 3 else "@default")
    if c == "agenda":
        return agenda(float(a[1]) if len(a) > 1 else 1, a[2] if len(a) > 2 else "")
    if c == "drive-search":
        return drive_search(a[1], int(a[2]) if len(a) > 2 else 15, a[3] if len(a) > 3 else "")
    if c == "drive-get":
        return drive_get(gmail.resolve(a[1]), a[2], a[3])
    if c == "expenses":
        return expenses(a[1] if len(a) > 1 else "")
    sys.exit(f"unknown command {c}")


if __name__ == "__main__":
    main()
