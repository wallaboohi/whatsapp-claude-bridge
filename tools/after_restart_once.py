"""One-shot: after the bridge agent restarts, open the automation editor (WhatsApp view) on the weather message for the owner
(owner 28.11: "לאחר הפעלה מחדש תזמן פתיחת עורך ההודעות ווצאפ על הודעת מזג האוויר לעריכה שלי עם כל הכלים").

    pythonw tools/after_restart_once.py            baseline = the newest agent.py process now; waits (up to 48h) for a newer one
It does nothing else: when the new agent has been up for SETTLE seconds it starts ppe-tracker/automation_editor.py --tab=weather
(http://127.0.0.1:8796, opens the browser) and exits. The log is agent/after_restart_once.log; a marker file keeps it from running twice."""
import datetime as dt
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
EDITOR_DIR = "<<YB_HOME_FWD>>/ppe-tracker"
LOG = ROOT + "/agent/after_restart_once.log"
DONE = ROOT + "/agent/after_restart_once.done"
SETTLE = 120
NO_WINDOW = 0x08000000


def log(m):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%d.%m %H:%M:%S} {m}\n")


def newest_agent():
    """Creation time (string, sortable) of the newest `python ... agent.py` process, or ''."""
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'python.*-X utf8 agent\\.py' -and $_.CommandLine -notmatch 'uv' } "
          "| ForEach-Object { $_.CreationDate.ToString('yyyyMMddHHmmss') } | Sort-Object | Select-Object -Last 1")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60, creationflags=NO_WINDOW)
    return (r.stdout or b"").decode("ascii", "ignore").strip()


def main():
    if os.path.exists(DONE):
        return
    base = newest_agent()
    log(f"watching; baseline agent start = {base}")
    end = time.time() + 48 * 3600
    while time.time() < end:
        time.sleep(15)
        try:
            cur = newest_agent()
        except Exception as e:  # noqa: BLE001
            log(f"check failed: {e}")
            continue
        if cur and cur > base:
            log(f"agent restarted ({cur}); waiting {SETTLE}s to settle")
            time.sleep(SETTLE)
            subprocess.Popen([sys.executable.replace("pythonw", "python"), "-X", "utf8", "automation_editor.py", "--tab=weather"], cwd=EDITOR_DIR,
                             creationflags=NO_WINDOW)
            open(DONE, "w").write(dt.datetime.now().isoformat())
            log("editor opened on the weather tab")
            return
    log("gave up after 48h")


if __name__ == "__main__":
    main()
