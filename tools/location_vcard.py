"""מחולל כרטיסי ביקור (vCard .vcf) וכרטיסי מיקום לוויז וגוגל מפות עבור הגשר
- יצירת כרטיס איש קשר vCard 3.0 (.vcf) לשיתוף מהיר בווצאפ (נשמר בלחיצה אחת בנייד של המקבל)
- יצירת כרטיס מיקום וניווט מהיר בוויז ובגוגל מפות לפי שם מקום או כתובת
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_DIR = os.path.join(ROOT, "scratch", "media")

def create_vcard(name: str, phone: str, email: str = "", org: str = "", title: str = "", note: str = "", out_path: Optional[str] = None) -> Dict[str, Any]:
    """יצירת קובץ vCard (.vcf) תואם וואטסאפ וספרי טלפונים."""
    clean_name = name.strip()
    clean_phone = phone.strip()
    if not clean_name or not clean_phone:
        return {"error": "נדרש שם ומספר טלפון"}

    safe_filename = re.sub(r'[\\/*?:"<>|]', "_", clean_name) + ".vcf"
    if not out_path:
        os.makedirs(MEDIA_DIR, exist_ok=True)
        out_path = os.path.join(MEDIA_DIR, safe_filename)

    vcf_content = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"FN;CHARSET=UTF-8:{clean_name}",
        f"N;CHARSET=UTF-8:;{clean_name};;;",
        f"TEL;TYPE=CELL,VOICE:{clean_phone}"
    ]
    if email:
        vcf_content.append(f"EMAIL;TYPE=INTERNET:{email.strip()}")
    if org:
        vcf_content.append(f"ORG;CHARSET=UTF-8:{org.strip()}")
    if title:
        vcf_content.append(f"TITLE;CHARSET=UTF-8:{title.strip()}")
    if note:
        vcf_content.append(f"NOTE;CHARSET=UTF-8:{note.strip()}")
    vcf_content.append("END:VCARD\n")

    try:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\r\n".join(vcf_content))

        return {
            "success": True,
            "name": clean_name,
            "phone": clean_phone,
            "vcf_path": out_path,
            "filename": safe_filename,
            "size_bytes": os.path.getsize(out_path)
        }
    except Exception as e:
        return {"error": f"שגיאה ביצירת vCard: {str(e)}"}

def create_location_card(place_name: str, address: Optional[str] = None) -> Dict[str, Any]:
    """יצירת כרטיס מיקום וקישורי Waze ו-Google Maps."""
    search_q = (place_name + " " + (address or "")).strip()
    encoded = urllib.parse.quote(search_q)
    url = f"https://nominatim.openstreetmap.org/search?q={encoded}&format=json&countrycodes=il&addressdetails=1&limit=1"
    headers = {"User-Agent": "WhatsAppBridge-IsraelGIS/2.0 (Yakir Bridge; Hebrew)"}

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if data:
            lat = data[0].get("lat")
            lon = data[0].get("lon")
            display_name = data[0].get("display_name")
        else:
            lat, lon = "", ""
            display_name = search_q

        waze_link = f"https://waze.com/ul?ll={lat},{lon}&navigate=yes" if lat and lon else f"https://waze.com/ul?q={encoded}"
        gmaps_link = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat and lon else f"https://www.google.com/maps/search/?api=1&query={encoded}"

        card_text = (
            f"📍 *מיקום:* {place_name}\n"
            f"🏢 *כתובת:* {display_name}\n"
            f"🚗 *ניווט Waze:* {waze_link}\n"
            f"🗺️ *Google Maps:* {gmaps_link}"
        )

        return {
            "success": True,
            "place_name": place_name,
            "display_name": display_name,
            "lat": lat,
            "lon": lon,
            "waze_link": waze_link,
            "google_maps_link": gmaps_link,
            "formatted_message": card_text
        }
    except Exception as e:
        return {"error": f"שגיאה ביצירת כרטיס מיקום: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/location_vcard.py vcard <name> <phone> [email] | location <place> [address]")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "vcard" and len(sys.argv) >= 4:
        em = sys.argv[4] if len(sys.argv) > 4 else ""
        print(json.dumps(create_vcard(sys.argv[2], sys.argv[3], em), ensure_ascii=False, indent=2))
    elif cmd in ("location", "map", "waze") and len(sys.argv) >= 3:
        addr = sys.argv[3] if len(sys.argv) > 3 else None
        print(json.dumps(create_location_card(sys.argv[2], addr), ensure_ascii=False, indent=2))
