"""Backup of the owner's Nextcloud (owner 28.11: "תסתכל בנקסטקלאוד מה גיביתי ותגבה אותו הדבר"): everything on the server, copied to Y:, READ-ONLY on the server
(only PROPFIND / GET; nothing is ever uploaded, changed or deleted there).

    python tools/pyenv.py run tools/nextcloud_mirror.py survey      what is on the server (folders, sizes, calendars, contacts, shares)
    python tools/pyenv.py run tools/nextcloud_mirror.py sync        copy every file that is missing or has another size (resumable; safe to run again and again)
    python tools/pyenv.py run tools/nextcloud_mirror.py status      how much is copied

Target: Y:/YB-bridge-memory/nextcloud-mirror/files/<same tree as the server>, plus calendar and contacts exports in .../dav/.
The login is in secrets/nextcloud.json (never printed, not in git). The copy is verified by size against the server's own number."""
import base64
import datetime as dt
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
CFG = json.load(open(ROOT + "/secrets/nextcloud.json", encoding="utf-8"))
BASE = CFG["base"].rstrip("/")
USER = CFG["user"]
AUTH = "Basic " + base64.b64encode(f"{USER}:{CFG['password']}".encode()).decode()
DEST = "Y:/YB-bridge-memory/nextcloud-mirror"
FILES = DEST + "/files"
STATE = DEST + "/sync_state.json"
NS = {"d": "DAV:", "oc": "http://owncloud.org/ns"}
BODY = b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><d:resourcetype/><d:getcontentlength/><oc:size/><d:getlastmodified/></d:prop></d:propfind>'
_lock = threading.Lock()
BAD = re.compile(r'[<>:"|?*\x00-\x1f]')


def req(path, method="GET", data=None, headers=None, timeout=120):
    h = {"Authorization": AUTH, "OCS-APIRequest": "true"}
    h.update(headers or {})
    return urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, method=method, headers=h), timeout=timeout)


def listdir(rel):
    """[(name, is_dir, size, mtime)] of one server folder (rel is url-quoted, '' = root)."""
    r = req(f"/remote.php/dav/files/{USER}/{rel}", "PROPFIND", BODY, {"Depth": "1"})
    root = ET.fromstring(r.read())
    out = []
    for x in root.findall("d:response", NS):
        href = urllib.parse.unquote(x.find("d:href", NS).text)
        name = href.rstrip("/").split("/")[-1]
        isdir = x.find(".//d:resourcetype/d:collection", NS) is not None
        sz = x.find(".//d:getcontentlength", NS)
        size = int(sz.text) if (sz is not None and sz.text) else 0
        mt = x.find(".//d:getlastmodified", NS)
        out.append((name, isdir, size, mt.text if mt is not None else ""))
    return out[1:]  # the first entry is the folder itself


def walk(rel=""):
    """Every file under rel: [(rel_path_unquoted, size)]."""
    files, stack = [], [rel]
    while stack:
        cur = stack.pop()
        for name, isdir, size, _ in listdir(cur):
            if cur == "" and name == "CamBackup-POCO":  # our own upload of Y:'s camera photos: copying it back would only duplicate them
                continue
            q = cur + urllib.parse.quote(name) + ("/" if isdir else "")
            if isdir:
                stack.append(q)
            else:
                files.append((urllib.parse.unquote(q), size))
    return files


def local(path):
    return FILES + "/" + "/".join(BAD.sub("_", p) for p in path.split("/"))


def fetch(item):
    path, size = item
    dst = local(path)
    if os.path.exists(dst) and os.path.getsize(dst) == size:
        return "skip", size
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    try:
        with req(f"/remote.php/dav/files/{USER}/" + urllib.parse.quote(path), timeout=300) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        if os.path.getsize(tmp) != size:
            os.remove(tmp)
            return "bad", size
        os.replace(tmp, dst)
        return "ok", size
    except Exception as e:  # noqa: BLE001
        return "err:" + str(e)[:80], size


def dav_exports():
    os.makedirs(DEST + "/dav", exist_ok=True)
    got = {}
    for name, url in (("calendar-personal.ics", f"/remote.php/dav/calendars/{USER}/personal/?export"),
                      ("contacts.vcf", f"/remote.php/dav/addressbooks/users/{USER}/contacts/?export")):
        try:
            data = req(url, timeout=120).read()
            open(f"{DEST}/dav/{name}", "wb").write(data)
            got[name] = len(data)
        except Exception as e:  # noqa: BLE001
            got[name] = "err " + str(e)[:60]
    return got


def survey():
    top = listdir("")
    out = {"top": []}
    for name, isdir, size, _ in top:
        if isdir:
            fl = walk(urllib.parse.quote(name) + "/")
            out["top"].append({"folder": name, "files": len(fl), "gb": round(sum(s for _, s in fl) / 1e9, 2)})
        else:
            out["top"].append({"file": name, "mb": round(size / 1e6, 1)})
    try:
        out["shares"] = len(json.loads(req("/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json").read())["ocs"]["data"])
    except Exception as e:  # noqa: BLE001
        out["shares"] = "err " + str(e)[:60]
    ics = req(f"/remote.php/dav/calendars/{USER}/personal/?export").read().decode("utf-8", "ignore")
    out["calendar_events"] = ics.count("BEGIN:VEVENT")
    vcf = req(f"/remote.php/dav/addressbooks/users/{USER}/contacts/?export").read().decode("utf-8", "ignore")
    out["contacts"] = vcf.count("BEGIN:VCARD")
    return out


def sync(workers=4):
    t0 = time.time()
    os.makedirs(DEST, exist_ok=True)
    files = walk("")
    total = sum(s for _, s in files)
    res = {"ok": 0, "skip": 0, "bad": 0, "err": 0, "bytes": 0}
    errs = []
    done = 0
    with ThreadPoolExecutor(workers) as ex:
        for status, size in ex.map(fetch, files):
            done += 1
            k = status.split(":")[0]
            res[k] += 1
            if k in ("ok",):
                res["bytes"] += size
            if k in ("bad", "err"):
                errs.append(status)
            if done % 200 == 0:
                json.dump({"at": dt.datetime.now().isoformat(timespec="seconds"), "done": done, "of": len(files), **res}, open(STATE, "w"))
    out = {"files_on_server": len(files), "gb_on_server": round(total / 1e9, 2), **res, "seconds": round(time.time() - t0), "dav": dav_exports(),
           "errors": errs[:10], "at": dt.datetime.now().isoformat(timespec="seconds")}
    json.dump(out, open(STATE, "w"), ensure_ascii=False)
    return out


def status():
    n = b = 0
    for dp, _, fs in os.walk(FILES):
        for f in fs:
            if not f.endswith(".part"):
                n += 1
                b += os.path.getsize(os.path.join(dp, f))
    last = json.load(open(STATE)) if os.path.exists(STATE) else {}
    return {"files_local": n, "gb_local": round(b / 1e9, 2), "last_run": last}


if __name__ == "__main__":
    cmd = (sys.argv[1:] or ["status"])[0]
    print(json.dumps({"survey": survey, "sync": sync, "status": status}[cmd](), ensure_ascii=False, indent=1))
