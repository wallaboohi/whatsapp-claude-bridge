"""Nextcloud backs up the camera photos that were moved from the phone to Y: (owner 01.12: "תעשה גיבוי אוטומטי בנקסטקלאוד ליעד של התמונות שאנחנו גוזרים שנקסטקלאוד יגבה משם").

Every file under Y:/תמונות מצלמת POCO יקיר/<YYYY>/<YYYY-MM>/ is uploaded (WebDAV PUT) to the server folder CamBackup-POCO/<same tree>. Only files that are missing there or have another
size are sent; each upload is verified by size from the server. Nothing is ever changed or deleted on Y: or on the server's other folders.

    python tools/pyenv.py run tools/nextcloud_photos_up.py sync     upload what is missing (resumable; prints one JSON line)
    python tools/pyenv.py run tools/nextcloud_photos_up.py status   how many are on Y: and how many are on the server
"""
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nextcloud_mirror as nc  # noqa: E402

SRC = "Y:/תמונות מצלמת POCO יקיר"
REMOTE = "CamBackup-POCO"
SKIP_EXT = (".part", ".db", ".tmp")


def dav(rel):
    return f"/remote.php/dav/files/{nc.USER}/" + "/".join(urllib.parse.quote(p) for p in rel.split("/"))


def mkcol(rel):
    try:
        nc.req(dav(rel), "MKCOL")
    except urllib.error.HTTPError as e:
        if e.code != 405:  # 405 = already exists
            raise


def remote_sizes(rel):
    try:
        r = nc.req(dav(rel) + "/", "PROPFIND", nc.BODY, {"Depth": "1"})
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    out = {}
    for x in ET.fromstring(r.read()).findall("d:response", nc.NS)[1:]:
        name = urllib.parse.unquote(x.find("d:href", nc.NS).text).rstrip("/").split("/")[-1]
        sz = x.find(".//d:getcontentlength", nc.NS)
        out[name] = int(sz.text) if sz is not None and sz.text else 0
    return out


def local_tree():
    res = {}
    for root, _, names in os.walk(SRC):
        rel = os.path.relpath(root, SRC).replace("\\", "/")
        for n in names:
            if n.lower().endswith(SKIP_EXT):
                continue
            res.setdefault("" if rel == "." else rel, {})[n] = os.path.getsize(os.path.join(root, n))
    return res


def sync():
    res = {"ok": 0, "skip": 0, "err": 0, "bytes": 0, "errors": []}
    mkcol(REMOTE)
    for rel, files in sorted(local_tree().items()):
        if not rel:
            continue
        path = REMOTE
        for part in rel.split("/"):
            path += "/" + part
            mkcol(path)
        have = remote_sizes(path) or {}
        for name, size in sorted(files.items()):
            if have.get(name) == size:
                res["skip"] += 1
                continue
            try:
                with open(f"{SRC}/{rel}/{name}", "rb") as f:
                    nc.req(dav(path + "/" + name), "PUT", f.read(), {"Content-Type": "application/octet-stream"}, timeout=600)
                if (remote_sizes(path) or {}).get(name) != size:
                    raise IOError("size mismatch after upload")
                res["ok"] += 1
                res["bytes"] += size
            except Exception as e:  # noqa: BLE001
                res["err"] += 1
                res["errors"].append(f"{rel}/{name}: {str(e)[:80]}")
    res["errors"] = res["errors"][:10]
    return res


def status():
    loc = local_tree()
    n_loc = sum(len(v) for v in loc.values())
    n_rem = 0
    for rel in loc:
        if rel:
            n_rem += len(remote_sizes(REMOTE + "/" + rel) or {})
    return {"on_y": n_loc, "on_server": n_rem}


if __name__ == "__main__":
    cmd = (sys.argv[1:] or ["status"])[0]
    print(json.dumps(sync() if cmd == "sync" else status(), ensure_ascii=False))
