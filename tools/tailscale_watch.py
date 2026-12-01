"""שומר החיבור לטלפון (יקיר 30.11): כש-Tailscale בטלפון כבוי או במצב "משולש אדום", Termux (דרך ntfy, מהאינטרנט הרגיל) מרים אותו, ואם הוא עדיין לא עונה
מבצע כיבוי והדלקה (phone_net.up כולל "reup"). רץ כל 15 דקות (משימה מתוזמנת "YB tailscale watch"). לא פועל אם המאזין בטלפון לא עונה (הטלפון כבוי או בלי אינטרנט).
יומן: agent/tailscale_watch.log. כשלון מדווח לקבוצת הלוג לא יותר מפעם בשעה.
    python tools/pyenv.py run tools/tailscale_watch.py"""
import datetime as dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
LOG = ROOT + "/agent/tailscale_watch.log"
STATE = ROOT + "/agent/tailscale_watch.json"


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%F %T} {msg}\n")


def main():
    import phone_net as pn
    if pn.ts_reachable(6):
        return "ok"
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    import phone_adb_revive as rv
    if not pn.send("ping", 20):
        # המאזין ב-Termux לא עונה: מנסים להחיות דרך ADB ברשת המקומית (Termux ואז Tailscale), לא יותר מפעם בשעה
        a = rv.revive("all")
        log(f"המאזין לא ענה; החייאה דרך ADB: {a}")
        if not pn.send("ping", 30):
            return "listener-down"
    r = pn.up(60)
    log(f"Tailscale לא ענה; ניסיון הרמה: {r.get('state')} {r.get('action', '')}")
    if r.get("state") != "ok":
        a = rv.revive("tailscale")  # הכפתור בהודעה לא הספיק: פותחים את האפליקציה ולוחצים על המתג
        log(f"הרמה דרך ההודעה נכשלה; לחיצה באפליקציה: {a}")
        if pn.ts_reachable(30):
            return "ok-adb"
        last = st.get("notified")
        if not last or time.time() - last > 3600:
            try:
                import phone_packs
                phone_packs.post("📱⚠️ *שומר החיבור:* Tailscale בטלפון לא עלה גם אחרי כיבוי והדלקה. צריך לפתוח אותו באפליקציה.")
                st["notified"] = time.time()
                json.dump(st, open(STATE, "w", encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                log("דיווח נכשל: " + str(e)[:80])
    return r.get("state")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(main())
