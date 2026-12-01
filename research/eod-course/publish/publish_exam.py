"""Publish an EOD exam as a temporary cloud link and collect results locally.

Flow requested by Yakir (25.11.2026): file goes up to web like Machta D suit-signing forms,
stays there while waiting for examinee; when examinee finishes, result is copied to local repo
and the link is closed on the internet.

This script handles the "publish" side for a static GitHub Pages repo.
Collection/closing is handled by collect_exam.py.

Usage:
  uv run -q --no-project python -I -X utf8 research/eod-course/publish/publish_exam.py \
    --site-repo <<YB_HOME_FWD>>/ppe-tracker/site \
    --site-url https://wallaboohi.github.io/ppe-form \
    --exam-id eod1-2-3-20261125-001 \
    --uid U123 --name "שם נבחן" \
    --submit-endpoint https://ntfy.sh/<topic>

Notes:
- Does NOT print or store secrets in git. Pass submit endpoint via arg/env; keep topic secret.
- Creates site/eod/<exam-id>.html (or --dest-name). Commits and pushes.
- The published HTML contains SUBMIT_ENDPOINT injected; examinee can also download JSON.
- Closing the link = remove the published file and git push (done by collect_exam.py --close or manually).
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COURSE_HTML = ROOT / "course" / "index.html"


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"cmd failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site-repo", required=True, help="Local git repo that publishes to GitHub Pages")
    ap.add_argument("--site-url", required=True, help="Base public URL, no trailing slash")
    ap.add_argument("--exam-id", required=True, help="Unique exam id/file slug")
    ap.add_argument("--uid", default="", help="Exam uid")
    ap.add_argument("--name", default="", help="Examinee display name")
    ap.add_argument("--tz", default="", help="ID number (optional)")
    ap.add_argument("--phone", default="", help="Phone (optional)")
    ap.add_argument("--role", default="", help="Role (optional)")
    ap.add_argument("--address", default="", help="Address (optional)")
    ap.add_argument("--submit-endpoint", default=os.environ.get("EOD_SUBMIT_ENDPOINT", ""), help="POST endpoint for result JSON")
    ap.add_argument("--dest-dir", default="eod", help="Directory inside site repo")
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    site = Path(args.site_repo)
    html = COURSE_HTML.read_text(encoding="utf-8")
    html = html.replace('const SUBMIT_ENDPOINT = "";', f'const SUBMIT_ENDPOINT = {json.dumps(args.submit_endpoint)};')
    # Inject exam metadata for traceability/prefill (personal details only in this published file)
    meta_obj = {"exam_id": args.exam_id, "uid": args.uid, "name": args.name, "displayName": args.name,
                "tz": args.tz, "phone": args.phone, "role": args.role, "address": args.address}
    meta_obj = {k: v for k, v in meta_obj.items() if v}
    meta = json.dumps(meta_obj, ensure_ascii=False)
    html = html.replace("const STAGES = [", f"const EXAM_META = {meta};\nconst STAGES = [", 1)

    dest_dir = site / args.dest_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{args.exam_id}.html"
    dest.write_text(html, encoding="utf-8")

    run(["git", "add", str(dest.relative_to(site))], cwd=site)
    msg = f"Publish EOD exam {args.exam_id}"
    r = subprocess.run(["git", "commit", "-m", msg], cwd=str(site), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr).lower():
        raise SystemExit(r.stdout + r.stderr)
    if not args.no_push:
        run(["git", "push", "origin", "HEAD:main"], cwd=site)

    url = f"{args.site_url.rstrip('/')}/{args.dest_dir}/{args.exam_id}.html"
    from urllib.parse import quote
    if args.uid or args.name:
        sep = "&" if "?" in url else "?"
        q = []
        if args.uid: q.append("uid=" + quote(args.uid))
        if args.name: q.append("name=" + quote(args.name))
        url = url + sep + "&".join(q)
    print("PUBLISHED", url)
    print("LOCAL", dest)
    print("CLOSE_WITH", f"uv run -q --no-project python -I -X utf8 research/eod-course/publish/collect_exam.py --site-repo {args.site_repo} --published {dest} --exam-id {args.exam_id} --close")


if __name__ == "__main__":
    main()