"""Merge exported EOD course result JSON files into data/toc-results.json.

Usage:
  uv run -q --no-project python -I -X utf8 research/eod-course/course/update_toc.py
  uv run -q --no-project python -I -X utf8 research/eod-course/course/update_toc.py path/to/result.json
"""
import json, glob, os, sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
TOC = os.path.join(BASE, "data", "toc-results.json")
RESULTS_DIR = os.path.join(BASE, "results")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def main(argv):
    toc = load_json(TOC, {"course_name": "EOD 1+2+3 מקטע D", "updated_at": None, "results": []})
    existing = toc.get("results", [])
    seen = {(r.get("person", {}).get("uid"), r.get("timestamp")) for r in existing}
    files = argv[1:] or glob.glob(os.path.join(RESULTS_DIR, "*.json"))
    added = 0
    for fp in files:
        r = load_json(fp, None)
        if not isinstance(r, dict) or r.get("course_name") != "EOD 1+2+3 מקטע D":
            continue
        key = (r.get("person", {}).get("uid"), r.get("timestamp"))
        if key in seen:
            continue
        r["_source_file"] = os.path.basename(fp)
        existing.append(r)
        seen.add(key)
        added += 1
    existing.sort(key=lambda r: r.get("timestamp") or "")
    toc["results"] = existing
    toc["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with open(TOC, "w", encoding="utf-8") as f:
        json.dump(toc, f, ensure_ascii=False, indent=2)
    print(f"updated {TOC} | results={len(existing)} added={added}")


if __name__ == "__main__":
    main(sys.argv)
