"""מנהרת SSH קבועה מהנייח לטלפון (יקיר 30.11): מעבירה את שרת הנגן (8806) ואת שרת האפליקציה (8807) לטלפון כ-localhost, בלי תלות ב-Tailscale.
הנייח פותח את החיבור לטלפון דרך Portwarp (phone-pw ב-~/.ssh/config) ושומר אותו חי; כשהוא נופל, מתחבר מחדש כל 10 שניות.
רץ כמשימה מתוזמנת ("YB phone tunnel") בכניסה, בלי חלון. מופע אחד: אם כבר רץ, יוצא בשקט.
    pythonw tools/phone_tunnel.py        מריץ בלולאה
יומן: agent/phone_tunnel.log"""
import datetime as dt
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
LOG = ROOT + "/agent/phone_tunnel.log"
LOCK_PORT = 18806  # נעילת מופע יחיד: פורט מקומי שרק מופע אחד יכול לתפוס
CMD = ["ssh", "-N", "-o", "ConnectTimeout=25", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
       "-o", "ServerAliveCountMax=3", "-o", "BatchMode=yes", "-R", "8806:127.0.0.1:8806", "-R", "8807:127.0.0.1:8807"]
HOSTS = [["phone"], ["adb"]]  # 1.12 evening: the Portwarp tunnel to the phone was deleted; the desktop reaches the phone over the LAN (alias phone), then adb reverse  # Portwarp (חינמי, נופל הרבה), ואז גיבוי: adb reverse דרך Tailscale (פורט sshd 8022 לא נגיש ב-Tailscale, ADB כן); מחליפים יעד בכל כשל
ADB_DEV = "192.168.0.176:5555"


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%F %T} {msg}\n")


def main():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return  # מופע אחר כבר רץ
    log("start")
    i = 0
    while True:
        h = HOSTS[i % len(HOSTS)]
        t0 = time.time()
        if h == ["adb"]:
            r = subprocess.run(["adb", "-s", ADB_DEV, "reverse", "tcp:8806", "tcp:8806"], capture_output=True, text=True, creationflags=0x08000000)
            r2 = subprocess.run(["adb", "-s", ADB_DEV, "reverse", "tcp:8807", "tcp:8807"], capture_output=True, text=True, creationflags=0x08000000)
            log(f"[adb] reverse קוד {r.returncode}/{r2.returncode} {(r.stderr + r2.stderr).strip()[-80:]}")
            time.sleep(60 if r.returncode == r2.returncode == 0 else 5)
            i += 1  # אחרי דקה בודקים שוב אם Portwarp חזר
            continue
        r = subprocess.run(CMD + h, capture_output=True, text=True, creationflags=0x08000000)
        up = int(time.time() - t0)
        log(f"[{h[-1]}] ssh יצא אחרי {up} שניות, קוד {r.returncode}: {(r.stderr or '').strip()[-120:]}")
        if up < 60:
            i += 1  # נכשל מהר: מנסים את היעד השני; מחזיק שעה-דקה = נשארים באותו יעד
        time.sleep(5)


if __name__ == "__main__":
    main()
