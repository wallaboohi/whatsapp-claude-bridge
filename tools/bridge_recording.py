"""The bridge's recording (owner 23.11): 24 hours of how the bridge behaved — faults, getting stuck, slowdowns, failures — gathered from
every log into one report, as material for fixing. Software only, no AI.

  python tools/bridge_recording.py --since 2026-11-23T00:42 [--send]

Writes agent/recordings/recording-<since>.md (the full report); --send also posts the short summary to the bridge-log group.
"""
import collections
import datetime as dt
import glob
import json
import os
import re
import sqlite3
import statistics
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT = os.path.join(ROOT, "agent")
FAULT_RE = re.compile(r"(?i)\b(error|failed|traceback|exception|database is locked|timed out|could not be sent|db lock)\b")


def _kind(line):
    t = re.sub(r"^\[[^\]]+\]\s*", "", line)
    t = re.sub(r"[0-9a-f]{8,}|\d+|[A-Z]:\\\S+|\S+@\S+", "#", t)
    return " ".join(t.split()[:7])[:90]


def _pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))] if xs else 0


def gather(since):
    s_iso = since.isoformat(sep=" ", timespec="seconds")
    rep = {"since": since.isoformat(timespec="minutes"), "until": dt.datetime.now().isoformat(timespec="minutes")}
    # 1. the agent's log: fault kinds, AIs that did not answer, restarts
    faults, down, restarts = collections.Counter(), collections.Counter(), 0
    now_iso = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
    for lf in [os.path.join(AGENT, "agent.log.1"), os.path.join(AGENT, "agent.log")]:
        if not os.path.exists(lf):
            continue
        at = ""
        for line in open(lf, encoding="utf-8", errors="replace"):
            # a line without its own time (a traceback's lines) belongs to the line before it; a time in the future is a test's
            # frozen clock that wrote into the real log (seen 13.11: "2026-12-31 23:59") — both bugs found 23.11
            if re.match(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\]", line):
                at = line[1:20]
            if not at or at < s_iso or at > now_iso:
                continue
            if "did not answer, no switch:" in line:
                down[line.split("no switch:", 1)[1].strip()[:80]] += 1
            elif FAULT_RE.search(line):
                faults[_kind(line)] += 1
            if "agent started" in line or "agent start" in line:
                restarts += 1
    rep["faults"] = faults.most_common(20)
    rep["did_not_answer"] = down.most_common(15)
    rep["restarts"] = restarts
    # 2. the commands: answer times, stuck, failed
    db = sqlite3.connect(f"file:{os.path.join(AGENT, 'agent.db')}?mode=ro", uri=True, timeout=20)
    rows = db.execute("SELECT id, at, answered, status, chat_jid, substr(text,1,70) FROM commands WHERE at >= ?", (s_iso[:16],)).fetchall()
    db.close()
    secs, slow, stuck, status = [], [], [], collections.Counter()
    now = dt.datetime.now()
    for cid, at, ans, st, chat, text in rows:
        status[st] += 1
        try:
            a = dt.datetime.fromisoformat(str(at).replace(" ", "T"))
        except ValueError:
            continue
        if ans:
            try:
                d = (dt.datetime.fromisoformat(str(ans).replace(" ", "T")) - a).total_seconds()
                if 0 <= d < 86400:
                    secs.append(d)
                    slow.append((d, at, text))
            except ValueError:
                pass
        elif st in ("running", "pending") and (now - a).total_seconds() > 900:
            stuck.append((at, st, text))
    rep["commands"] = {"total": len(rows), "status": dict(status), "p50": _pct(secs, 0.5), "p90": _pct(secs, 0.9),
                       "slowest": sorted(slow, reverse=True)[:8], "stuck": stuck[:10]}
    # 3. every provider's requests: statuses, latency, empty answers
    prov = {}
    for f in glob.glob(os.path.join(AGENT, "providers", "*", "requests.log")):
        name = os.path.basename(os.path.dirname(f))
        if name in ("probe", "_rules"):  # the bridge's own checks, not a provider
            continue
        st, lat, empty, length = collections.Counter(), [], 0, 0
        for line in open(f, encoding="utf-8", errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if str(r.get("at", "")).replace("T", " ") < s_iso or "status" not in r:
                continue
            st[r["status"]] += 1
            if r.get("seconds") is not None:
                lat.append(r["seconds"])
            if r.get("status") == 200 and r.get("answer_chars") == 0 and not r.get("tool_calls"):
                empty += 1
            if r.get("finish") == "length":
                length += 1
        if st:
            prov[name] = {"status": dict(st), "p50": _pct(lat, 0.5), "p90": _pct(lat, 0.9), "empty": empty, "length": length}
    rep["providers"] = prov
    # 4. the supervision log: loops, fat context, stuck routing, failed
    sup = collections.Counter()
    sp = os.path.join(AGENT, "supervision.log")
    if os.path.exists(sp):
        for line in open(sp, encoding="utf-8"):
            m = re.match(r"^(\d\d)\.(\d\d) (\d\d:\d\d)", line)
            if not m:
                continue
            n = int((re.search(r"×(\d+)", line) or [0, 1])[1])
            for flag, word in (("לולאה", "loop"), ("הקשר שמן", "fat"), ("תקוע בניתוב", "stuck"), ("נכשל", "failed")):
                if flag in line:
                    sup[(line.split(" | ")[0][12:] if " | " in line else "?", word)] += n
    rep["supervision"] = [(f"{p} · {w}", n) for (p, w), n in sup.most_common(15)]
    # 5. memory: forgetting and uncited rules
    mem = collections.Counter()
    cp = os.path.join(AGENT, "continuity_log.jsonl")
    if os.path.exists(cp):
        for line in open(cp, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("at", "") < since.isoformat():
                continue
            if r.get("reason"):
                mem[(r["provider"], r["reason"])] += 1
            if r.get("uncited"):
                mem[(r["provider"], "ציטוט בלי מקור")] += 1
    rep["memory"] = [(f"{p} · {why}", n) for (p, why), n in mem.most_common(10)]
    return rep


def to_markdown(rep):
    L = [f"# הקלטת הגשר — {rep['since'].replace('T', ' ')} עד {rep['until'].replace('T', ' ')}", ""]
    c = rep["commands"]
    L += ["## הודעות", f"- סה\"כ {c['total']} · לפי מצב: {c['status']}",
          f"- זמן תשובה: חציון {c['p50']:.0f} שנ׳ · 90% עד {c['p90']:.0f} שנ׳", "### האיטיות ביותר"]
    L += [f"- {d:.0f} שנ׳ · {at} · {t}" for d, at, t in c["slowest"]] or ["- אין"]
    L += ["### תקועות (מעל 15 דקות בלי תשובה)"] + ([f"- {at} · {st} · {t}" for at, st, t in c["stuck"]] or ["- אין"])
    L += ["", "## ספקים — סטטוסים וזמני תגובה"]
    for n, p in sorted(rep["providers"].items(), key=lambda kv: -sum(kv[1]["status"].values())):
        L.append(f"- {n}: {p['status']} · חציון {p['p50']:.1f} שנ׳ · 90% {p['p90']:.1f} שנ׳"
                 + (f" · ריקות {p['empty']}" if p["empty"] else "") + (f" · נעצר באורך {p['length']}" if p["length"] else ""))
    L += ["", "## בינות שלא ענו (הסיבה שהוצגה)"] + ([f"- {n}× {w}" for w, n in rep["did_not_answer"]] or ["- אין"])
    L += ["", "## תקלות ביומן (לפי סוג)"] + ([f"- {n}× {k}" for k, n in rep["faults"]] or ["- אין"])
    L += ["", "## פיקוח — לולאות, הקשר שמן, תקיעה בניתוב, כישלונות"] + ([f"- {n}× {k}" for k, n in rep["supervision"]] or ["- אין"])
    L += ["", "## זיכרון — שכחות וציטוטים בלי מקור"] + ([f"- {n}× {k}" for k, n in rep["memory"]] or ["- אין"])
    L += ["", f"הפעלות מחדש של הסוכן: {rep['restarts']}"]
    return "\n".join(L) + "\n"


def summary(rep, path):
    c = rep["commands"]
    worst = sorted(rep["providers"].items(), key=lambda kv: -sum(v for k, v in kv[1]["status"].items() if str(k) != "200"))[:3]
    lines = [f"🎙️ *הקלטת הגשר — 24 שעות* ({rep['since'][5:16].replace('T', ' ')} עד {rep['until'][5:16].replace('T', ' ')})",
             f"• {c['total']} הודעות · זמן תשובה חציון {c['p50']:.0f} שנ׳, 90% עד {c['p90']:.0f} שנ׳ · תקועות: {len(c['stuck'])}",
             "• ספקים עם הכי הרבה שגיאות: " + (", ".join(f"{n} ({sum(v for k, v in p['status'].items() if str(k) != '200')})"
                                                      for n, p in worst) or "אין"),
             "• תקלות מובילות: " + ("; ".join(f"{n}× {k[:40]}" for k, n in rep["faults"][:3]) or "אין"),
             "• פיקוח: " + ("; ".join(f"{n}× {k}" for k, n in rep["supervision"][:3]) or "אין לולאות או תקיעות"),
             f"הדוח המלא: {os.path.relpath(path, ROOT).replace(os.sep, '/')}"]
    return "\n".join(lines)


def send(text):
    cfg = json.load(open(os.path.join(AGENT, "config.json"), encoding="utf-8"))
    chat = cfg.get("log_group") or cfg.get("claude_group")
    tok = open(os.path.join(ROOT, "whatsapp-bridge", "store", "api_token"), encoding="utf-8").read().strip()
    body = json.dumps({"recipient": chat, "message": "🤖 " + text}).encode()
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765/api/send", data=body,
                           headers={"Content-Type": "application/json; charset=utf-8", "Authorization": "Bearer " + tok}), timeout=30)


if __name__ == "__main__":
    args = sys.argv[1:]
    since = dt.datetime.fromisoformat(args[args.index("--since") + 1]) if "--since" in args else dt.datetime.now() - dt.timedelta(hours=24)
    rep = gather(since)
    out_dir = os.path.join(AGENT, "recordings")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"recording-{since:%Y%m%d-%H%M}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(to_markdown(rep))
    s = summary(rep, path)
    print(s)
    if "--send" in args:
        send(s)
