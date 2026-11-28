"""The phone's map and its monitoring (owner 28.11: "מפה את ההגדרות, הורד את מפרט מערכת ההפעלה כדי שתדע יותר ממני על האפשרויות בטלפון, תציע מיטובים,
תנטר מצבוי ותן לי דיווחים"). Pure code over adb (via tools/phone_access.py), no AI.

    python tools/phone_map.py map        full map: hardware, OS, every setting namespace, properties, features, services, packages and their permissions
                                         -> agent/home/phone-map/*.txt (raw) and agent/home/PHONE-MAP.md (readable)
    python tools/phone_map.py monitor    one reading: battery, temperature, storage, memory, screen, network, the apps the bridge depends on, Shizuku;
                                         appended to agent/phone_monitor.jsonl; prints the alerts of this reading (the bridge's Shmulik runs it every 30 minutes)
    python tools/phone_map.py report     today's summary (min/max, alerts, down periods) for the daily ledger / a message to the owner
    python tools/phone_map.py optimize   proposals only (nothing is changed): what would make the phone more reliable for the bridge, from the live state

Alerts: battery under 20% and not charging; temperature over 42 C (battery) or 75 C (SoC); free storage under 10%; available memory under 8%; an app the bridge
needs (Termux, Tailscale, Shizuku, WhatsApp, the dialer) not running or not exempt from battery optimization; adb or Shizuku down.
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_access as pa  # noqa: E402

ROOT = pa.ROOT.replace("\\", "/")
OUT = ROOT + "/agent/home/phone-map"
DOC = ROOT + "/agent/home/PHONE-MAP.md"
LOG = ROOT + "/agent/phone_monitor.jsonl"
CRITICAL = {"com.termux": "Termux (sshd, מאזין ntfy)", "com.tailscale.ipn": "Tailscale", "moe.shizuku.privileged.api": "Shizuku", "com.whatsapp": "WhatsApp",
            "com.google.android.dialer": "החייגן", "com.termux.boot": "Termux:Boot", "com.termux.api": "Termux:API"}


def sh(cmd, timeout=60):
    rc, out = pa.adb("shell", cmd, timeout=timeout)
    return out


def map_all():
    os.makedirs(OUT, exist_ok=True)
    files = {"settings-system": "settings list system", "settings-secure": "settings list secure", "settings-global": "settings list global",
             "properties": "getprop", "features": "pm list features", "services": "service list", "packages-user": "pm list packages -3 -f",
             "packages-system": "pm list packages -s -f", "permissions-granted-dangerous": "dumpsys package | grep -E 'permission.*granted=true' | sort | uniq -c | sort -rn | head -150",
             "battery": "dumpsys battery", "deviceidle": "dumpsys deviceidle", "thermal": "dumpsys thermalservice | head -80", "display": "dumpsys display | head -80",
             "audio": "dumpsys audio | head -120", "telecom": "dumpsys telecom | head -80", "cpuinfo": "cat /proc/cpuinfo | head -40", "meminfo": "cat /proc/meminfo"}
    sizes = {}
    for name, cmd in files.items():
        txt = sh(cmd, timeout=120)
        with open(f"{OUT}/{name}.txt", "w", encoding="utf-8", newline="\n") as f:
            f.write(txt + "\n")
        sizes[name] = len(txt.splitlines())
    props = dict(re.findall(r"\[([^\]]+)\]: \[([^\]]*)\]", open(f"{OUT}/properties.txt", encoding="utf-8").read()))
    g = props.get
    mem = re.search(r"MemTotal:\s+(\d+)", open(f"{OUT}/meminfo.txt", encoding="utf-8").read())
    disk = sh("df -h /data | tail -1").split()
    L = ["# מפת הטלפון (נוצר אוטומטית ע\"י `tools/phone_map.py map`; הנתונים הגולמיים ב-`agent/home/phone-map/`)", "",
         f"נמדד: {dt.datetime.now():%d.%m.%Y %H:%M}", "", "## חומרה ותוכנה",
         f"- דגם: {g('ro.product.marketname') or g('ro.product.model')} ({g('ro.product.model')}, קוד {g('ro.product.name')})",
         f"- מעבד: {g('ro.soc.manufacturer') or 'MediaTek'} {g('ro.soc.model')} · {open(f'{OUT}/cpuinfo.txt', encoding='utf-8').read().count('processor')} ליבות · {g('ro.product.cpu.abi')}",
         f"- זיכרון: {int(mem.group(1)) // 1024 // 1024 if mem else '?'} GB · אחסון נתונים: {disk[1] if len(disk) > 1 else '?'} (פנוי {disk[3] if len(disk) > 3 else '?'})",
         f"- מערכת: Android {g('ro.build.version.release')} (SDK {g('ro.build.version.sdk')}) · HyperOS {g('ro.mi.os.version.name')} · אזור {g('ro.miui.region')} · עדכון אבטחה {g('ro.build.version.security_patch')}",
         f"- בנייה: `{g('ro.build.fingerprint')}`",
         f"- נעילת אתחול: {'נעול' if g('ro.boot.flash.locked') == '1' else 'פתוח'} · אימות אתחול: {g('ro.boot.verifiedbootstate')} · מצב vbmeta: {g('ro.boot.vbmeta.device_state')}", "",
         "## קבצים גולמיים (שורות)"] + [f"- `{k}.txt` — {v}" for k, v in sizes.items()]
    pk = open(f"{OUT}/packages-user.txt", encoding="utf-8").read().count("package:")
    ps = open(f"{OUT}/packages-system.txt", encoding="utf-8").read().count("package:")
    L += ["", f"## אפליקציות: {pk} משתמש · {ps} מערכת · {sizes['features']} יכולות מערכת (pm list features)", "",
          "## מה רלוונטי לגשר", "- צינורות גישה: ראה `PHONE-ACCESS.md`; ניטור שוטף: `phone_map.py monitor`; הצעות: `phone_map.py optimize`."]
    with open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return {"ok": True, "files": sizes}


def monitor(write=True):
    s = pa.screen()
    if not s.get("answers"):
        r = {"at": dt.datetime.now().isoformat(timespec="seconds"), "adb": False}
        r["alerts"] = ["adb לטלפון לא עונה"]
    else:
        out = sh("dumpsys battery | grep -E 'level|AC powered|USB powered|temperature|status'; echo ===; df /data | tail -1; echo ===; grep -E 'MemTotal|MemAvailable' /proc/meminfo; "
                 "echo ===; dumpsys thermalservice | grep -m1 'mName=SOC'; echo ===; ps -A | grep -E 'termux|tailscale|shizuku_server|whatsapp' | awk '{print $NF}'; echo ===; "
                 "dumpsys deviceidle whitelist | grep -E 'termux|tailscale'; echo ===; settings get secure navigation_mode", timeout=60)
        parts = out.split("===")
        b = dict(re.findall(r"(\w[\w ]*?):\s*(\S+)", parts[0]))
        level = int(b.get("level", -1))
        charging = b.get("AC powered") == "true" or b.get("USB powered") == "true"
        temp_c = int(b.get("temperature", 0)) / 10
        d = parts[1].split() if len(parts) > 1 else []
        total_kb, used_kb = (int(d[1]), int(d[2])) if len(d) > 3 and d[1].isdigit() else (0, 0)
        free_pct = round(100 - used_kb * 100 / total_kb, 1) if total_kb else None
        mem = dict(re.findall(r"(Mem\w+):\s+(\d+)", parts[2] if len(parts) > 2 else ""))
        mem_pct = round(int(mem.get("MemAvailable", 0)) * 100 / int(mem["MemTotal"]), 1) if mem.get("MemTotal") else None
        soc = re.search(r"mValue=([\d.]+)", parts[3] if len(parts) > 3 else "")
        procs = (parts[4] if len(parts) > 4 else "")
        r = {"at": dt.datetime.now().isoformat(timespec="seconds"), "adb": True, "battery": level, "charging": charging, "battery_c": temp_c,
             "soc_c": float(soc.group(1)) if soc else None, "storage_free_pct": free_pct, "mem_avail_pct": mem_pct, "awake": s.get("awake"), "locked": s.get("locked"),
             "termux": "com.termux" in procs, "tailscale": "tailscale" in procs, "shizuku": "shizuku_server" in procs, "whatsapp": "com.whatsapp" in procs}
        al = []
        if level >= 0 and level < 20 and not charging:
            al.append(f"סוללה {level}% ולא בטעינה")
        if temp_c >= 42:
            al.append(f"הסוללה חמה: {temp_c}°C")
        if r["soc_c"] and r["soc_c"] >= 75:
            al.append(f"המעבד חם: {r['soc_c']}°C")
        if free_pct is not None and free_pct < 10:
            al.append(f"אחסון פנוי {free_pct}%")
        if mem_pct is not None and mem_pct < 8:
            al.append(f"זיכרון פנוי {mem_pct}%")
        for key, he in (("termux", "Termux לא רץ"), ("tailscale", "Tailscale לא רץ"), ("shizuku", "Shizuku לא רץ")):
            if not r[key]:
                al.append(he)
        r["alerts"] = al
    if write:
        with open(LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return r


def readings(day=None):
    day = day or dt.date.today().isoformat()
    out = []
    try:
        for l in open(LOG, encoding="utf-8"):
            if l.startswith('{"at": "' + day):
                out.append(json.loads(l))
    except OSError:
        pass
    return out


def report(day=None):
    rs = readings(day)
    if not rs:
        return {"day": day or dt.date.today().isoformat(), "readings": 0}
    ok = [r for r in rs if r.get("adb")]
    alerts = {}
    for r in rs:
        for a in r.get("alerts", []):
            alerts[a] = alerts.get(a, 0) + 1
    num = lambda k: [r[k] for r in ok if r.get(k) is not None]
    return {"day": rs[0]["at"][:10], "readings": len(rs), "adb_down": len(rs) - len(ok),
            "battery": [min(num("battery")), max(num("battery"))] if num("battery") else None,
            "battery_c_max": max(num("battery_c")) if num("battery_c") else None, "soc_c_max": max(num("soc_c")) if num("soc_c") else None,
            "storage_free_pct_min": min(num("storage_free_pct")) if num("storage_free_pct") else None, "alerts": alerts}


def optimize():
    """Proposals from the live state — nothing is changed."""
    r = monitor(write=False)
    P = []
    wl = sh("dumpsys deviceidle whitelist | grep -E '^user'")
    for pkg, he in CRITICAL.items():
        if pkg not in wl:
            P.append(f"{he} ({pkg}) לא פטור מחיסכון בסוללה: `adb shell dumpsys deviceidle whitelist +{pkg}` (בטוח וחוזר אחורה עם `-`)")
    if not r.get("shizuku"):
        P.append("Shizuku לא רצה: `python tools/phone_access.py shizuku` (אחרי כל אתחול של הטלפון צריך להפעיל מחדש)")
    if sh("settings get global stay_on_while_plugged_in").strip() in ("0", "null", ""):
        P.append("המסך נכבה גם בטעינה: `settings put global stay_on_while_plugged_in 3` יחזיק את המסך דלוק כשהטלפון מחובר (נוח ללכידת מסך ולחיצות; לא מומלץ ללא הרשאה כי צורך חשמל)")
    if sh("settings get global adb_enabled").strip() == "1" and not sh("getprop persist.adb.tcp.port").strip():
        P.append("ADB ב-Tailscale (5555) נסגר באתחול: אין פורט קבוע שנשמר. `adb_keeper` מרים אותו לבד, אבל אפשר לבדוק `setprop persist.adb.tcp.port 5555` (דורש הרשאה גבוהה)")
    if r.get("storage_free_pct") is not None and r["storage_free_pct"] > 30:
        P.append(f"אחסון פנוי {r['storage_free_pct']}%: מספיק מקום להקלטות (שעת שיחה ב-Opus ≈ 15–30MB)")
    if r.get("soc_c") and r["soc_c"] > 55:
        P.append(f"המעבד {r['soc_c']}°C בזמן שהטלפון מחובר: טעינה ולכידה במקביל מחממות; כדאי להימנע מהקלטה מתמשכת בטעינה מהירה")
    return {"proposals": P, "reading": r}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "monitor"
    fn = {"map": map_all, "monitor": monitor, "report": report, "optimize": optimize}.get(cmd)
    if not fn:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(fn(), ensure_ascii=False))
