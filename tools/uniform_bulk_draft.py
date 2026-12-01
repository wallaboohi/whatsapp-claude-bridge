"""טיוטת קבלת סט מדים חדש לכל מי ששלח מידה: כרטיס אחד, ✅ אחד, כל עובד מקבל הודעה אישית עם הקישור האישי שלו (יקיר 26.11.2026).

    uv run -q --no-project python -I -X utf8 tools/uniform_bulk_draft.py            # הרצה יבשה: רשימה, קישורים ובדיקות, בלי לשלוח
    WA_CARD_CHAT=<jid קבוצת הבקרה> uv run ... tools/uniform_bulk_draft.py --create  # יוצר את הטיוטה המיוחדת בגשר

הכלל "אישור אחד = הודעה אחת" מוחרג כאן במפורש (kind=bulk בגשר), רק לטיוטה הזו ולרשימה שבכרטיס.
לפני היצירה נבדק לכל נמען שהקישור שלו פותח את הנתונים שלו ושל איש אחר לא (פענוח הקובץ המוצפן והשוואת שם וטלפון).
"""
import base64, json, os, re, subprocess, sys, urllib.request

PPE = "<<YB_HOME_FWD>>/ppe-tracker"
sys.path.insert(0, PPE)
os.chdir(PPE)
import make_uniform as mu  # noqa: E402

# מי שלא מקבל: אין מידה (מנדי), לא מקבלים (מגי, מדלסי: לא במאגר המידות בכלל)
EXCLUDE = {"מנחם (מנדי) זרביב"}
# טלפונים שחסרים במסד העובדים (הלל: מהטיוטות הקודמות אליו; יקיר: הטלפון הראשי שלו)
PHONE_FIX = {"הלל אריה רוטמן": "972534217611", "יקיר בוחבוט": "<<YB_OWNER_PHONE>>"}

TEXT = """🤖 שלום *{first}*! 🫡

הגיעו המדים הטקטיים החדשים, סט מדהים! 😎🔥
הזמנו לכל אחד בדיוק לפי המידה שהוא עצמו רשם, אז הכול כבר מוכן ומחכה לך.

📝 אין מה למלא: המידות והפריטים כבר בפנים. רק קוראים וחותמים.
⏱️ זה ייקח פחות משתי דקות: {link}

צוות מקצועי אמיתי צריך גם להיראות ככה 💪🦾

*מערכת האוטומציה של המקטע מצדיעה לך, {first}* 🫡

🤖
בנחת, בנועם, בשלווה ובאהבת הבריאות 🙏

תודה על שיתוף הפעולה,
מערכת האוטומציה של מקטע D 🤖"""


def intl(p):
    d = re.sub(r"\D", "", p or "")
    return "972" + d[1:] if d.startswith("0") else d


def check_link(link, name, phone):
    """הקישור חייב לפתוח בדיוק את הנתונים של הנמען הזה."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    uid, key = link.split("#u=")[1].split(".")
    raw = open(f"{PPE}/site/p/{uid}.bin", "rb").read()
    data = json.loads(AESGCM(base64.urlsafe_b64decode(key + "==")).decrypt(raw[:12], raw[12:], None))
    assert data["n"] == name, f"{name}: הקישור פותח את {data['n']}"
    if phone:
        assert intl(data.get("phone")) in ("", phone), f"{name}: טלפון בקישור שונה"
    return data


def main():
    create = "--create" in sys.argv
    mu.build_page()
    items, seen_links = [], set()
    for name, r in mu.roster().items():
        if name in EXCLUDE or not r[6]:
            continue
        p = mu.person(name)
        phone = PHONE_FIX.get(name) or intl(p["phone"])
        assert phone, f"{name}: אין טלפון"
        link, _ = mu.link(name)
        assert link not in seen_links, "קישור כפול"
        seen_links.add(link)
        d = check_link(link, name, phone)
        assert d["shirt"] == r[6] and d["pants"] in (r[7], ""), f"{name}: מידות שונות"
        first = name.split()[0]
        items.append({"to": phone + "@s.whatsapp.net", "name": name, "text": TEXT.format(first=first, link=link),
                      "_sizes": f"{d['shirt']}/{d['pants'] or 'ייבחר בטופס'}"})
    for i, it in enumerate(items, 1):
        print(i, it["name"], it["to"].split("@")[0], it["_sizes"])
    print("נמענים:", len(items), "· קישורים ייחודיים:", len(seen_links))
    if not create:
        return
    card = os.environ.get("WA_CARD_CHAT")
    assert card, "חסר WA_CARD_CHAT"
    subprocess.run(["git", "-C", f"{PPE}/site", "add", "p", "uniform.html"], check=True)
    subprocess.run(["git", "-C", f"{PPE}/site", "commit", "-m", "uniform: personal links 26.11"], check=False)
    subprocess.run(["git", "-C", f"{PPE}/site", "push", "origin", "HEAD:main"], check=True)
    token = open("<<YB_HOME_FWD>>/whatsapp-mcp/whatsapp-bridge/store/api_token").read().strip()
    body = json.dumps({"title": "מדים טקטיים חדשים", "card_chat": card,
                       "items": [{k: v for k, v in it.items() if k != "_sizes"} for it in items]}).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:8765/api/bulk_draft", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    print(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))


if __name__ == "__main__":
    main()
