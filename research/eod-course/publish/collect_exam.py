"""Collect submitted EOD exam results into local repo and optionally close the cloud link.

Usage examples:
  # Save a downloaded JSON result into local repo:
  uv run -q --no-project python -I -X utf8 research/eod-course/publish/collect_exam.py --save result.json

  # Poll ntfy topic (secret in env, not in git) and save new results:
  set EOD_NTFY_TOPIC=<secret-topic>
  uv run -q --no-project python -I -X utf8 research/eod-course/publish/collect_exam.py --poll-ntfy --close --site-repo <<YB_HOME_FWD>>/ppe-tracker/site --published <<YB_HOME_FWD>>/ppe-tracker/site/eod/<id>.html

Behavior:
- Saves results under research/eod-course/results/<YYYY-MM-DD>/ .
- Updates research/eod-course/course/data/toc-results.json.
- --close removes the published file from the site repo, commits and pushes, closing the internet link.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
TOC = ROOT / "course" / "data" / "toc-results.json"


def save_result(obj, source_name="result.json"):
    day = datetime.now().strftime("%Y-%m-%d")
    out_dir = RESULTS / day
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in source_name)
    out = out_dir / f"{ts}_{safe}"
    out.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    toc = []
    if TOC.exists():
        try: toc = json.loads(TOC.read_text(encoding="utf-8"))
        except Exception: toc = []
    toc.append({"saved_at": datetime.now().isoformat(timespec="seconds"), "file": str(out.relative_to(ROOT)), "person": obj.get("person", {}), "average_123": obj.get("average_123"), "overall_pass": obj.get("overall_pass"), "stages": obj.get("stages", [])})
    TOC.parent.mkdir(parents=True, exist_ok=True)
    TOC.write_text(json.dumps(toc, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def close_link(site_repo, published):
    site = Path(site_repo)
    pub = Path(published)
    if pub.exists():
        run(["git", "rm", "-f", str(pub.relative_to(site))], cwd=site)
    else:
        # already removed locally; try git rm anyway
        subprocess.run(["git", "rm", "-f", str(pub.relative_to(site))], cwd=str(site), capture_output=True, text=True)
    r = subprocess.run(["git", "commit", "-m", f"Close EOD exam link {pub.name}"], cwd=str(site), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr).lower():
        raise SystemExit(r.stdout + r.stderr)
    run(["git", "push", "origin", "HEAD:main"], cwd=site)


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"cmd failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def poll_ntfy(topic, exam_id=None, since="10m"):
    url = f"https://ntfy.sh/{topic}/json?poll=1&since={since}"
    req = urllib.request.Request(url, headers={"Accept": "application/x-ndjson"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read().decode("utf-8", errors="replace")
    saved = []
    for line in data.splitlines():
        if not line.strip(): continue
        try: msg = json.loads(line)
        except Exception: continue
        if msg.get("event") != "message": continue
        body = msg.get("message") or ""
        try: obj = json.loads(body)
        except Exception: continue
        if exam_id and obj.get("exam_id") != exam_id and obj.get("person", {}).get("uid") != exam_id:
            # allow either explicit exam_id or uid match; if exam_id not present keep it only when not filtering
            pass
        if obj.get("course_name") != "EOD 1+2+3 מקטע D": continue
        saved.append(save_result(obj, f"ntfy_{msg.get('id','msg')}.json"))
    return saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", help="Save a local JSON result file")
    ap.add_argument("--poll-ntfy", action="store_true")
    ap.add_argument("--ntfy-topic", default=os.environ.get("EOD_NTFY_TOPIC", ""))
    ap.add_argument("--since", default="10m")
    ap.add_argument("--exam-id", default="")
    ap.add_argument("--close", action="store_true")
    ap.add_argument("--site-repo", default="")
    ap.add_argument("--published", default="")
    args = ap.parse_args()

    if args.save:
        obj = json.loads(Path(args.save).read_text(encoding="utf-8"))
        out = save_result(obj, Path(args.save).name)
        print("SAVED", out)
    if args.poll_ntfy:
        if not args.ntfy_topic:
            raise SystemExit("Missing --ntfy-topic or EOD_NTFY_TOPIC")
        outs = poll_ntfy(args.ntfy_topic, args.exam_id or None, args.since)
        for o in outs: print("SAVED", o)
        if not outs: print("NO_RESULTS")
    if args.close:
        if not args.site_repo or not args.published:
            raise SystemExit("--close requires --site-repo and --published")
        close_link(args.site_repo, args.published)
        print("CLOSED", args.published)
    if not args.save and not args.poll_ntfy and not args.close:
        ap.print_help()


if __name__ == "__main__":
    main()