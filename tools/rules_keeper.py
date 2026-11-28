"""The keeper of ONE file: agent/home/bridge_rules.md (owner 28.11: "הסוכן ידאג שקובץ חוקי הגשר מסודר, בהיר וברור ויתעסק רק בקובץ הזה: מיטוב המסר, חידוד ההנחיות והבהרת החוקים בפני המתארח בגשר").

The mechanism is code; the future bridge agent (a local model) only WRITES PROPOSALS through it. It cannot touch anything but this file, cannot drop a rule silently, and cannot
change the file without the owner's approval:

  python tools/pyenv.py run tools/rules_keeper.py lint                 quality report: rules too long, no date/who, duplicates, overrides, runs on long lines, files out of sync
  python tools/pyenv.py run tools/rules_keeper.py propose <file>       <file> = the proposal in the tidy format ([R###] title + indented lines). Compared with the live file word by word:
                                                                       what changed / was moved / is new / is missing. A rule that is missing must be listed as "[מבוטל R###: סיבה]".
                                                                       Nothing is changed; the proposal and its summary are saved in agent/home/rules/proposals/
  python tools/pyenv.py run tools/rules_keeper.py apply <proposal> --owner-approved [--target <file>]
                                                                       writes the live file: untouched rules keep their original lines, changed ones are replaced, new ones appended;
                                                                       the old file goes to Y:/YB-bridge-memory/_recycle first; every change is logged in agent/home/rules/CHANGELOG.md.
                                                                       Without --owner-approved it refuses (the flag is passed only after the owner's explicit yes).
"""
import datetime as dt
import difflib
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules_tidy as rt  # noqa: E402

ROOT = rt.ROOT
LIVE = rt.SRC
FOLDER = ROOT + "/agent/home/rules"
RECYCLE = "Y:/YB-bridge-memory/_recycle"
MAX_WORDS = 90   # a rule longer than this is hard for a hosted AI to hold: the agent should tighten it (a proposal, never automatic)


def words(t):
    return rt.words(t)


def live_rules():
    return {i: r for i, r in enumerate(rt.parse(), 1)}


def parse_proposal(path):
    """[(id or None, title, body)] and the list of cancelled ids."""
    txt = open(path, encoding="utf-8-sig").read()
    out, cancelled, cur = [], [], None
    for line in txt.splitlines():
        if line.startswith("##") or line.startswith("====") or not line.strip():
            continue
        m = re.match(r"^\[(R\d+|NEW)\]\s*(.*)$", line)
        c = re.match(r"^\[מבוטל (R\d+):?\s*(.*?)\]\s*$", line)
        if c:
            cancelled.append((c.group(1), c.group(2)))
            cur = None
        elif m:
            cur = [m.group(1), m.group(2), []]
            out.append(cur)
        elif cur is not None and line.startswith("    "):
            cur[2].append(line.strip())
    return [(a, b, " ".join(c)) for a, b, c in out], cancelled


def tidy_ids():
    """The id of every live rule as the tidy file numbers them (so proposals written from it match)."""
    _, rules, _ = rt.build()
    return {r["id"]: r for r in rules}


def lint():
    rules = rt.parse()
    out = []
    for r in rules:
        n = len(words(r["body"]))
        if n > MAX_WORDS:
            out.append(f"ארוך ({n} מילים): {r['title'][:70]}")
        if not rt.DATE.search(r["title"]):
            out.append(f"בלי תאריך בכותרת: {r['title'][:70]}")
        if "יקיר" not in r["title"] and "כלל" not in r["title"]:
            out.append(f"לא כתוב ממי הכלל: {r['title'][:70]}")
    _, _, groups = rt.build()
    dup = [(a, b) for i, a in enumerate(rules) for b in rules[i + 1:] if rt.similar(a, b) >= 0.6]
    out += [f"חשד לכפילות: «{a['title'][:45]}» / «{b['title'][:45]}»" for a, b in dup]
    ov = [r for r in rules if rt.OVERRIDE.search(r["body"]) or rt.OVERRIDE.search(r["title"])]
    out += [f"מצהיר שהוא גובר/מחליף כלל אחר, לוודא מי תקף: {r['title'][:70]}" for r in ov]
    return {"rules": len(rules), "findings": len(out), "details": out}


def propose(path):
    ids = tidy_ids()
    new, cancelled = parse_proposal(path)
    cancelled_ids = {c[0] for c in cancelled}
    rep = {"same": 0, "changed": [], "new": [], "missing": [], "cancelled": sorted(cancelled_ids)}
    seen = set()
    for rid, title, body in new:
        if rid == "NEW" or rid not in ids:
            rep["new"].append(title[:80])
            continue
        seen.add(rid)
        old = ids[rid]
        if words(old["title"] + " " + old["body"]) == words(title + " " + body):
            rep["same"] += 1
        else:
            d = difflib.unified_diff(words(old["body"]), words(body), lineterm="", n=0)
            rep["changed"].append({"id": rid, "title": old["title"][:70], "diff": " ".join(x for x in d if x[:1] in "+-" and x[:3] not in ("+++", "---"))[:400]})
    rep["missing"] = [f"{i}: {ids[i]['title'][:70]}" for i in ids if i not in seen and i not in cancelled_ids]
    os.makedirs(FOLDER + "/proposals", exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = f"{FOLDER}/proposals/{stamp}.txt"
    shutil.copy2(path, dst)
    L = [f"הצעה {stamp}: זהות {rep['same']} · שונו {len(rep['changed'])} · חדשים {len(rep['new'])} · מבוטלים {len(rep['cancelled'])} · חסרים בלי הצהרה {len(rep['missing'])}"]
    L += [f"• שונה {c['id']} {c['title']}: {c['diff']}" for c in rep["changed"]] + [f"• חדש: {n}" for n in rep["new"]] + [f"• חסר ולא הוצהר כמבוטל: {m}" for m in rep["missing"]]
    open(f"{FOLDER}/proposals/{stamp}.summary.txt", "w", encoding="utf-8").write("\n".join(L) + "\n")
    rep["saved"], rep["can_apply"] = dst, not rep["missing"]
    return rep


def apply(path, target=None, approved=False):
    if not approved:
        return {"ok": False, "error": "refused: the owner's approval is required (--owner-approved after his explicit yes)"}
    rep = propose(path)
    if rep["missing"]:
        return {"ok": False, "error": "a rule is missing without a [מבוטל ...] line", "missing": rep["missing"]}
    live = target or LIVE
    ids = tidy_ids()
    new, cancelled = parse_proposal(path)
    cancelled_ids = {c[0] for c in cancelled}
    lines = open(live, encoding="utf-8").read().split("\n")
    raw_of = {i: r["raw"] for i, r in ids.items()}
    out_blocks, changed_log = [], []
    for rid, title, body in new:
        if rid in ids and words(ids[rid]["title"] + " " + ids[rid]["body"]) == words(title + " " + body):
            out_blocks.append(raw_of[rid])  # untouched: the original lines, byte for byte
        else:
            out_blocks.append([f"- *{title}* {body}"])
            changed_log.append(f"{rid or 'NEW'}: {title[:70]}")
    os.makedirs(RECYCLE, exist_ok=True)
    bak = f"{RECYCLE}/bridge_rules.md.before-keeper-{dt.datetime.now():%Y%m%d-%H%M%S}"
    shutil.copy2(live, bak)
    text = "\n".join(l for blk in out_blocks for l in blk) + "\n"
    open(live, "w", encoding="utf-8", newline="\n").write(text)
    os.makedirs(FOLDER, exist_ok=True)
    with open(FOLDER + "/CHANGELOG.md", "a", encoding="utf-8") as f:
        f.write(f"\n## {dt.datetime.now():%d.%m.%Y %H:%M} (אושר ע\"י יקיר)\n- גיבוי: {bak}\n" + "".join(f"- {x}\n" for x in changed_log) + "".join(f"- בוטל {c}\n" for c in sorted(cancelled_ids)))
    return {"ok": True, "backup": bak, "changed": len(changed_log), "cancelled": sorted(cancelled_ids), "rules_now": len(out_blocks), "target": live}


if __name__ == "__main__":
    import json
    a = sys.argv[1:]
    if not a or a[0] == "lint":
        r = lint()
        print(json.dumps({"rules": r["rules"], "findings": r["findings"]}, ensure_ascii=False))
        print("\n".join(r["details"][:25]))
    elif a[0] == "propose":
        print(json.dumps(propose(a[1]), ensure_ascii=False, indent=1))
    elif a[0] == "apply":
        tgt = a[a.index("--target") + 1] if "--target" in a else None
        print(json.dumps(apply(a[1], tgt, "--owner-approved" in a), ensure_ascii=False, indent=1))
