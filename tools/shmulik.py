"""שמוליק — האחראי על המקרא ועל תוכני העניינים (יקיר 26.11.2026).

כלי בקוד הגשר, בלתי תלוי בספק בינה: כל ספק רק מפעיל אותו; התוצאה זהה תמיד.
    uv run -q --no-project python -I -X utf8 tools/shmulik.py [run|report] [--quiet]

מה הוא עושה בכל ריצה (אחרי כל קומיט דרך pre-commit, בלולאה כל 30 דקות בגשר, ובהתקנת כלי):
  1. בונה מחדש את תוכן העניינים הממוכן (tools/build_file_index.py).
  2. רושם אוטומטית במקרא (tools/toolbox.json, capabilities) כל כלי שקיים בקוד ואינו רשום: התיאור נלקח משורת הכותרת של הקובץ.
  3. מריץ את docs_check (כלים, נקודות קצה, נתיבים שבורים) ובודק גם שרישומי המקרא תואמים את המצב בפועל.
  4. כותב את התוצאה ל-agent/home/SHMULIK.md ומדפיס שורת סיכום. לעולם לא חוסם, ולא מוחק רישום.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
HOME = ROOT + "/agent/home"
REG = ROOT + "/tools/toolbox.json"
PY = [sys.executable, "-I", "-X", "utf8"]
sys.path.insert(0, ROOT + "/tools")


def sh(*args, timeout=300):
    r = subprocess.run(PY + list(args), cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return (r.stdout or "").strip()


def describe(rel):
    """שורת הכותרת של הכלי: docstring / הערת פתיחה / כותרת README."""
    p = os.path.join(ROOT, rel)
    if os.path.isdir(p):
        p = os.path.join(p, "README.md")
    try:
        lines = open(p, encoding="utf-8-sig", errors="replace").read().splitlines()[:25]
    except OSError:
        return os.path.basename(rel)
    for ln in lines:
        t = ln.strip().lstrip("#").strip().strip('"\'').strip()
        t = re.sub(r"^(rem|REM|::)\s+", "", t)
        t = re.sub(r"^(/\*+|\*+|//+)\s*", "", t).strip().rstrip("*/").strip()
        if len(t) > 6 and not t.startswith(("!", "-*-", "@echo", "$")):
            return t[:160]
    return os.path.basename(rel)


def register_missing(missing):
    """רשומה אחת לכל קובץ (יקיר 01.12.2026): קובץ שכבר רשום במקרא — ידנית, בסריקה או כאן — לא נרשם שוב,
    והתיאור בעברית מגיע מ-HE של תוכן העניינים ולא נכתב באנגלית."""
    import toolbox_sync
    d = json.load(open(REG, encoding="utf-8"))
    ids = {t["id"] for t in d["tools"]}
    files = toolbox_sync.registered_files(d["tools"])
    added = []
    for rel in missing:
        if rel in files or any(x in toolbox_sync.SKIP_DIRS for x in rel.split("/")) or os.path.basename(rel).startswith("."):
            continue
        # תיקייה היא לא כלי, ועותק גיבוי/סיופאי של קובץ אינו כלי נוסף (01.12.2026)
        if not os.path.isfile(os.path.join(ROOT, rel)) or re.search(r"\.(bak|orig|old|supply)([.-]|$)|~$", rel):
            continue
        stem = os.path.splitext(os.path.basename(rel))[0]
        if stem in ids:
            stem = stem + "_" + os.path.splitext(rel)[1].lstrip(".")
        if stem in ids:
            continue
        he, why = toolbox_sync.hebrew_label(rel, describe(rel))
        if not he:  # אין תרגום ב-HE: לא כותבים אנגלית ליקיר, רושמים את שם הקובץ ומודיעים בסוף
            he, why = stem, ""
        d["tools"].append({"id": stem, "he": he, "kind": "script", "probe": stem, "paths": [ROOT + "/" + rel], "status": "installed",
                           "install": "", "why": why or he, "kw": stem.replace("_", " ") + " " + rel, "use": rel,
                           "auto": "shmulik"})
        ids.add(stem)
        files.add(rel)
        added.append(rel)
    if added:
        with open(REG, "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    return added


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    import docs_check
    sh(ROOT + "/tools/build_file_index.py")
    first = docs_check.check()
    added = register_missing(first["tools_not_documented"])
    sh(ROOT + "/tools/docs_check.py")
    left = docs_check.check()
    mism = [ln for ln in sh(ROOT + "/tools/toolbox.py", "check").splitlines() if "⚠️" in ln]
    # owner 28.11: Shmulik also guards the owner's spec files (phone access, automations): regenerates their documents, lists what is out of
    # sync and proposes changes (proposals only)
    import shmulik_specs
    spec_gaps, spec_props, spec_docs = shmulik_specs.run_all(live="--no-live" not in argv)
    open_gaps = sum(len(v) for v in left.values()) + len(mism) + len(spec_gaps)
    # owner 28.11: the daily ledger (what was asked, built, closed, still open) is refreshed on every run, by code
    try:
        import daily_ledger
        ledger = daily_ledger.run([])
    except Exception as e:  # never blocks the rest
        ledger = [{"error": f"{type(e).__name__} {str(e)[:100]}"}]
    out = ["# שמוליק — מצב המקרא ותוכני העניינים", "",
           "נבנה אוטומטית ב-`tools/shmulik.py` (כלי בגשר, לא תלוי בספק בינה).", "",
           f"## נרשמו אוטומטית במקרא בריצה האחרונה ({len(added)})"] + [f"- {x}" for x in added or ["אין"]]
    out += ["", f"## פערים פתוחים ({open_gaps})"]
    for k, v in left.items():
        out += [f"- {k}: {x}" for x in v]
    out += [f"- רישום לא תואם את המצב בפועל: {m}" for m in mism]
    out += [f"- {g}" for g in spec_gaps]
    if not open_gaps:
        out.append("- אין")
    if spec_props:
        out += ["", f"## הצעות לשינוי ({len(spec_props)}) — שמוליק לא מבצע לבד"] + [f"- {x}" for x in spec_props]
    out += ["", "## הפנקס היומי", "- `agent/home/LEDGER.md` (אינדקס) ו-`agent/home/ledger/<תאריך>.md`: " + "; ".join(
        (f"{r['day']}: בקשות {r['asked']}, קומיטים {r['commits']}, פתוחים {r['open_now']}" if "day" in r else r["error"]) for r in ledger)]
    if spec_docs:
        out += ["", "## מסמכים שעודכנו מהמפרטים", *[f"- {d}" for d in spec_docs]]
    with open(HOME + "/SHMULIK.md", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print(f"שמוליק: נרשמו {len(added)} · פערים פתוחים {open_gaps}" + ("".join(f"\n  + {x}" for x in added) if "--quiet" not in argv else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
