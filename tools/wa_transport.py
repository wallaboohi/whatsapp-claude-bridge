"""הקראה דרך ווצאפ (יקיר 30.11): ההקראה נשלחת כהודעה קולית לקבוצת "גשר ויוי", ו-ntfy מעיר את הטלפון בפקודה "playwa <גודל> <מזהה>".
הסקריפט בטלפון (tools/phone/play-wa.sh) מוצא בתיקיית ההודעות הקוליות רק את הקובץ שהוכרז, משמיע ועונה "played <מזהה>".
בלי ADB ובלי Tailscale: הכל דרך האינטרנט. מצב מסירה "wa" ב-agent/narration.json ("player": {"mode": "wa"}).
    python tools/wa_transport.py <קובץ ogg>     שולח ובודק מקצה לקצה"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
sys.path.insert(0, ROOT + "/tools")
GROUP = "120363412177199876@g.us"  # גשר ויוי
ACK_WAIT_S = 75


def send_voice(path):
    tok = open(ROOT + "/whatsapp-bridge/store/api_token", encoding="utf-8").read().strip()
    body = json.dumps({"recipient": GROUP, "media_path": os.path.abspath(path)}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/send", data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    r = json.loads(urllib.request.urlopen(req, timeout=120).read().decode() or "{}")
    return bool(r.get("success", True)), r


def deliver(path, iid):
    """שולח לקבוצה, מעיר את הטלפון וממתין לאישור השמעה. מחזיר (הצלחה, סיבה)."""
    import phone_net as pn
    ok, r = send_voice(path)
    if not ok:
        return False, "שליחה לקבוצה נכשלה: " + str(r)[:120]
    at = pn._post(f"playwa {os.path.getsize(path)} {iid}")
    end = time.time() + ACK_WAIT_S
    while time.time() < end:
        time.sleep(2)
        for a in pn._acks(at):
            if a.startswith(f"stopped {iid}"):  # יקיר עצר בטלפון: נחשב טופל, בלי חזרה להשמעה ב-ADB
                return True, a
            if a.endswith(iid) or f" {iid} " in a + " " or a.startswith((f"played {iid}", f"nofile {iid}")):
                return a.startswith("played"), a
    return False, "אין אישור מהטלפון"


def stop():
    """עוצר את כל ההקראות בטלפון (השמעה ותור)."""
    import phone_net as pn
    pn._post("stopwa")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["stop"]:
        stop()
        sys.exit(0)
    p = sys.argv[1]
    t0 = time.time()
    print(deliver(p, "t" + str(int(t0))), round(time.time() - t0, 1), "s")
