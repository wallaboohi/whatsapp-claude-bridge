"""פיקוח על שמוליק ועל מערכת ההקשרים (יקיר 28.11: "מנגנון פיקוח על שמוליק שיוודא דיוק ואיבוד הקשרים ויציע פתרונות לשמוליק"). קוד בלבד, בלי בינה.
שמוליק מתחזק את המקרא, השיוך והתמצות; כאן בודקים אותו: האם משהו אבד, התיישן או נסדק, ומציעים לו מה לתקן. הפלט: agent/home/context/audit.md ורשימת ממצאים להצעות.

    python tools/pyenv.py run tools/context_audit.py            מריץ ומדפיס
בדיקות: (1) lint של העץ · (2) גודל חדר הקבלה מול התקציב · (3) קטלוג הכלים עדכני מול הקוד · (4) כלל חי שנמצא גם ב-rules_retired (יחזור ויתנגש) ·
(5) כלל שמתאר הגדרה שהקוד כבר לא מחזיק (למשל report.exempt) · (6) כלים ששוחררו כלא מתאימים ויומן כשלים · (7) סשנים בלי שם · (8) פעולות שמורות בלי exec."""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
CTX = ROOT + "/agent/home/context"
OUT = CTX + "/audit.md"
NL = chr(10)


def _setting(*path):
    try:
        d = json.load(open("C:/Users/walla/ppe-tracker/segment_d.json", encoding="utf-8"))
        for p in path:
            d = d[p]
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


# כלל שמזכיר הגדרה בקוד: (הטקסט בכלל, ערך נדרש בפועל, תיאור). אם הקוד השתנה והכלל לא, שמוליק מקבל הצעה.
CLAIMS = [("report.exempt=true", lambda: _setting("report", "exempt") is True, "הדוח היומי מוחרג (segment_d.json report.exempt)")]


def audit():
    import context_nodes as cn
    import tools_catalog as tc
    findings = []
    nodes, rmap = cn.load()
    findings += [("עץ", x) for x in cn.lint()]
    total = len(cn.assemble([]))
    cap = nodes["reception"].get("total_budget_chars", 12000)
    if total > cap:
        findings.append(("גודל", f"חדר הקבלה {total} תווים מעל התקציב {cap}: לתמצת מקרא או להעביר כללי בסיס למסדרון"))
    saved = tc.load_cat()
    live = len(tc.scan_mcp()) + len(tc.scan_scripts()) + len(tc.scan_box()) + len(tc.scan_connections()) + len(tc.scan_runbooks())
    if live != len(saved["tools"]):
        findings.append(("קטלוג", f"קטלוג הכלים לא מעודכן: בקוד {live} פריטים ובקטלוג {len(saved['tools'])}. להריץ tools_catalog.py build"))
    rules = cn.rules_by_key()
    try:
        import rules_keeper as rk
        ret = {rk._nk(l) for l in open(rk.RETIRED, encoding="utf-8").read().splitlines() if l.lstrip().startswith("- ")}
        for k, r in rules.items():
            if rk._nk(r["raw"][0]) in ret:
                findings.append(("כללים", f"כלל חי שרשום גם ב-rules_retired (יתנגש בסנכרון): {r['title'][:60]}"))
    except Exception as e:  # noqa: BLE001
        findings.append(("כללים", f"בדיקת rules_retired נכשלה: {type(e).__name__}"))
    for token, check, what in CLAIMS:
        for k, r in rules.items():
            if token in r["title"] + r["body"] and not check():
                findings.append(("עדכניות", f"כלל מתאר {what} אבל הקוד כבר לא מחזיק את זה: {r['title'][:60]}"))
    log = CTX + "/context_log.jsonl"
    if os.path.exists(log):
        week = (dt.datetime.now() - dt.timedelta(days=7)).isoformat()
        ev = [json.loads(x) for x in open(log, encoding="utf-8") if x.strip()]
        ev = [e for e in ev if e["at"] >= week]
        bad = [e for e in ev if e.get("outcome") in ("failed", "wrong-tool")]
        if bad:
            findings.append(("שימוש", f"{len(bad)} שחרורים כושלים או של כלי לא מתאים בשבוע האחרון: לבדוק מקרא או שיוך (אחרון: {bad[-1].get('node')})"))
    idxp = CTX + "/sessions_index.json"
    idx = json.load(open(idxp, encoding="utf-8")) if os.path.exists(idxp) else {}
    sd = CTX + "/sessions"
    unnamed = [f[:-6] for f in (os.listdir(sd) if os.path.isdir(sd) else []) if f.endswith(".jsonl") and f[:-6] not in idx]
    if unnamed:
        findings.append(("סשנים", f"{len(unnamed)} סשנים בלי שם: שמוליק צריך לתת שם ונושא ({', '.join(unnamed[:3])})"))
    try:
        rb = json.load(open(CTX + "/runbooks.json", encoding="utf-8"))["runbooks"]
        noexec = [r["id"] for r in rb if not r.get("exec") and not r.get("disabled")]
        if len(noexec) > len(rb) / 2:
            findings.append(("ארגז", f"רוב הפעולות השמורות בלי exec ({len(noexec)} מתוך {len(rb)}): להפוך פקודות לסקריפט שרץ בקוד"))
    except (OSError, ValueError):
        pass
    return findings, total


def run():
    findings, total = audit()
    L = [f"# פיקוח על ההקשרים · {dt.datetime.now():%d.%m.%Y %H:%M}", "", f"חדר קבלה: {total} תווים · ממצאים: {len(findings)}", ""]
    L += [f"- [{k}] {v}" for k, v in findings] or ["- הכל תקין"]
    open(OUT, "w", encoding="utf-8", newline="\n").write(NL.join(L) + NL)
    return findings


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    f = run()
    print(NL.join(f"[{k}] {v}" for k, v in f) or "הכל תקין")
