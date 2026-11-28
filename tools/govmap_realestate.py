"""איתור כתובות, נדל\"ן ופנקסי מקרקעין בישראל (Real Estate, Cadastre & Address Geocoder)
- איתור כתובת (עיר, רחוב, מספר) -> קואורדינטות GPS, מיקוד רשמי, שכונה, קישורי ניווט ל-Waze ו-Google Maps
- בדיקת גוש וחלקה מול מאגר פנקסי המקרקעין הרשמי (Data.gov.il tabu_asset) -> סוג בעלות (מדינה, רשות מקומית, פרטי)
- הפקת קישור ישיר להנפקת נסח טאבו מקוון
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

HEADERS = {"User-Agent": "WhatsAppBridge-IsraelGIS/2.0 (Yakir Bridge; Hebrew)"}
TABU_RESOURCE_ID = "a1a91496-d692-4420-bc21-3487600b71a5"

def _get_json(url: str, timeout: int = 15) -> Any:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def address_info(query: str) -> Dict[str, Any]:
    """איתור כתובת, מיקוד רשמי, קואורדינטות וקישורי ניווט."""
    clean_q = query.strip()
    if not clean_q:
        return {"error": "כתובת ריקה"}

    encoded = urllib.parse.quote(clean_q)
    url = f"https://nominatim.openstreetmap.org/search?q={encoded}&format=json&countrycodes=il&addressdetails=1&limit=3"
    try:
        data = _get_json(url)
        if not data:
            return {"found": False, "query": clean_q, "message": "הכתובת לא אותרה. נסה לפרט עיר ורחוב."}

        top = data[0]
        addr = top.get("address", {})
        lat = top.get("lat")
        lon = top.get("lon")

        waze_url = f"https://waze.com/ul?ll={lat},{lon}&navigate=yes"
        gmaps_url = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"

        return {
            "found": True,
            "query": clean_q,
            "display_name": top.get("display_name"),
            "city": addr.get("city") or addr.get("town") or addr.get("village") or addr.get("suburb", ""),
            "road": addr.get("road", ""),
            "house_number": addr.get("house_number", ""),
            "postcode": addr.get("postcode", ""),
            "neighbourhood": addr.get("neighbourhood", ""),
            "district": addr.get("state") or addr.get("county", ""),
            "lat": lat,
            "lon": lon,
            "waze_link": waze_url,
            "google_maps_link": gmaps_url
        }
    except Exception as e:
        return {"error": f"שגיאה באיתור כתובת: {str(e)}"}

def cadastre_ownership(gush: int, helka: Optional[int] = None) -> Dict[str, Any]:
    """בדיקת סוג בעלות מקרקעין לפי גוש וחלקה מול מאגר פנקסי המקרקעין הממשלתי."""
    try:
        gush_int = int(gush)
    except (ValueError, TypeError):
        return {"error": "מספר גוש לא תקין"}

    filters: Dict[str, Any] = {"גוש": gush_int}
    if helka is not None:
        try:
            filters["חלקה"] = int(helka)
        except (ValueError, TypeError):
            pass

    params = {
        "resource_id": TABU_RESOURCE_ID,
        "filters": json.dumps(filters, ensure_ascii=False),
        "limit": 10
    }
    url = "https://data.gov.il/api/3/action/datastore_search?" + urllib.parse.urlencode(params)
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])
        tabu_voucher_url = f"https://ecom.gov.il/voucherspa/input/441"

        if not records:
            return {
                "found": False,
                "gush": gush_int,
                "helka": helka,
                "message": "לא נמצאו רשומות עבור גוש זה במאגר הפתוח",
                "tabu_voucher_link": tabu_voucher_url
            }

        sample = records[0]
        results = []
        for r in records:
            results.append({
                "gush": r.get("גוש"),
                "helka": r.get("חלקה"),
                "sub_helka": r.get("תת חלקה"),
                "ownership_type": r.get("סוג בעלות"),
                "registration_method": r.get("תיאור שיטה")
            })

        return {
            "found": True,
            "gush": gush_int,
            "helka": helka,
            "records_count": len(results),
            "primary_ownership_type": sample.get("סוג בעלות"),
            "results": results,
            "tabu_voucher_link": tabu_voucher_url
        }
    except Exception as e:
        return {"error": f"שגיאה בשאילתת מקרקעין: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/govmap_realestate.py address <query> | cadastre <gush> [helka]")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "address" and len(sys.argv) > 2:
        print(json.dumps(address_info(" ".join(sys.argv[2:])), ensure_ascii=False, indent=2))
    elif cmd in ("cadastre", "tabu", "gush") and len(sys.argv) > 2:
        h = int(sys.argv[3]) if len(sys.argv) > 3 else None
        print(json.dumps(cadastre_ownership(int(sys.argv[2]), h), ensure_ascii=False, indent=2))
