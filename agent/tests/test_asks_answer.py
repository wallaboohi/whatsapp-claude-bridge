"""Owner 23.11 evening: a request ends when its subject has an answer — a commit that cites it is only noted, nothing closes by itself."""
import datetime as dt
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import asks  # noqa: E402


def test_a_commit_is_noted_and_the_request_stays_open(tmp_path):
    db = str(tmp_path / "agent.db")
    when = dt.datetime.now().replace(second=0, microsecond=0)
    i = asks.record("ctl@g.us", "m1", when.isoformat(sep=" "), "תבנה לי את מנגנון החדרים עכשיו בבקשה", path=db)
    repo = tmp_path / "repo"
    repo.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *a], capture_output=True)
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", f"rooms (owner {when:%d.%m %H:%M})")
    assert asks.sync_commits(path=db, repos=(str(repo),)) == 1
    open_ = asks.open_asks(path=db)
    assert [r[0] for r in open_] == [i], "still open — a commit is not an answer"
    assert "ממתין למענה" in asks.prompt_block(path=db) and "קומיט לבד לא סוגר" in asks.prompt_block(path=db)
    assert asks.sync_commits(path=db, repos=(str(repo),)) == 0, "noted once"
