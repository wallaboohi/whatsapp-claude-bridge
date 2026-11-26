"""מאגרי מידע ישראליים פתוחים (Data.gov.il & Hebcal) עבור הגשר
כולל שאילתות בזמן אמת ללא צורך במפתח:
- כלי רכב ברישוי (מספר רכב -> דגם, שנתון, תוקף טסט, בעלות, רמת בטיחות)
- רשם החברות (ח.פ או שם חברה -> סטטוס, כתובת, מטרת חברה)
- כלי רכב עם תו נכה (בדיקת זכאות לפי מספר רכב)
- לוח שנה עברי, פרשת שבוע וזמני כניסת/יציאת שבת (Hebcal)
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) WhatsAppBridge/2.0"}

def _get_json(url: str, timeout: int = 15) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def vehicle_info(plate: str) -> Dict[str, Any]:
    """חיפוש רכב במאגר כלי רכב פעילים ברישוי של משרד התחבורה.
    
    Args:
        plate: מספר רכב (ספרות בלבד או עם מקפים)
    """
    clean_plate = re.sub(r"\D", "", str(plate))
    if not clean_plate:
        return {"error": "מספר רכב לא תקין"}
    
    res_id = "053cea08-09bc-40ec-8f7a-156f0677aff3"
    url = f"https://data.gov.il/api/3/action/datastore_search?resource_id={res_id}&q={clean_plate}&limit=5"
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])
        matched = [r for r in records if str(r.get("mispar_rechev", "")).strip() == clean_plate]
        if not matched and records:
            matched = records
        if not matched:
            return {"found": False, "plate": clean_plate, "message": "רכב לא נמצא במאגר הפעיל"}
        
        r = matched[0]
        # נבדוק גם אם יש תו נכה במאגר
        disabled_check = disabled_badge(clean_plate)
        has_disabled_tag = disabled_check.get("has_badge", False)

        return {
            "found": True,
            "plate": clean_plate,
            "manufacturer": r.get("tozeret_nm", ""),
            "model": r.get("degem_nm", ""),
            "commercial_name": r.get("kinuy_mishari", ""),
            "year": r.get("shnat_yitzur", ""),
            "trim_level": r.get("ramat_gimur", ""),
            "fuel_type": r.get("sug_delek_nm", ""),
            "color": r.get("tzeva_rechev", ""),
            "ownership": r.get("baalut", ""),
            "test_expiry": r.get("tokef_dt", ""),
            "safety_level": r.get("ramat_eivzur_betihuti", ""),
            "has_disabled_badge": has_disabled_tag,
            "disabled_badge_details": disabled_check if has_disabled_tag else None,
            "raw": r
        }
    except Exception as e:
        return {"error": f"שגיאה בגישה למאגר כלי רכב: {str(e)}"}

def disabled_badge(plate: str) -> Dict[str, Any]:
    """בדיקה האם קיים תו נכה לרכב.
    
    Args:
        plate: מספר רכב
    """
    clean_plate = re.sub(r"\D", "", str(plate))
    res_id = "c8b9f9c8-4612-4068-934f-d4acd2e3c06e"
    url = f"https://data.gov.il/api/3/action/datastore_search?resource_id={res_id}&q={clean_plate}&limit=5"
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])
        matched = [r for r in records if str(r.get("MISPAR RECHEV", "")).strip() == clean_plate]
        if matched:
            r = matched[0]
            return {
                "has_badge": True,
                "plate": clean_plate,
                "issue_date": r.get("TAARICH HAFAKAT TAG", ""),
                "badge_type": r.get("SUG TAG", "")
            }
        return {"has_badge": False, "plate": clean_plate}
    except Exception as e:
        return {"error": f"שגיאה בבדיקת תו נכה: {str(e)}"}

def company_info(query: str) -> Dict[str, Any]:
    """חיפוש חברה ברשם החברות של רשות התאגידים לפי שם או ח.פ.
    
    Args:
        query: מספר ח.פ (51xxxxxxx) או שם חברה
    """
    res_id = "f004176c-b85f-4542-8901-7b3176f9a054"
    clean_query = query.strip()
    encoded = urllib.parse.quote(clean_query)
    url = f"https://data.gov.il/api/3/action/datastore_search?resource_id={res_id}&q={encoded}&limit=5"
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])
        if not records:
            return {"found": False, "query": clean_query, "message": "לא נמצאו תוצאות ברשם החברות"}
        
        results = []
        for r in records:
            results.append({
                "company_number": r.get("מספר חברה", ""),
                "company_name": r.get("שם חברה", ""),
                "english_name": r.get("שם באנגלית", ""),
                "status": r.get("סטטוס חברה", ""),
                "company_type": r.get("סוג תאגיד", ""),
                "incorporation_date": r.get("תאריך התאגדות", ""),
                "purpose": r.get("מטרת החברה", ""),
                "address": f"{r.get('שם ישוב', '')} {r.get('רחוב', '')} {r.get('בית', '')}".strip()
            })
        return {"found": True, "count": len(results), "companies": results}
    except Exception as e:
        return {"error": f"שגיאה בגישה לרשם החברות: {str(e)}"}

def jewish_calendar(city: str = "IL-Jerusalem") -> Dict[str, Any]:
    """קבלת מועדי ישראל, פרשת שבוע, זמני כניסת ויציאת שבת ותאריך עברי.
    
    Args:
        city: עיר בישראל (IL-Jerusalem, IL-Tel_Aviv, IL-Haifa, IL-Beer_Sheva)
    """
    url = f"https://www.hebcal.com/shabbat?cfg=json&city={city}&b=1"
    try:
        data = _get_json(url)
        items = data.get("items", [])
        candle_lighting = None
        havdalah = None
        parasha = None
        hebrew_date = None
        
        for it in items:
            cat = it.get("category")
            if cat == "candles" and not candle_lighting:
                candle_lighting = {"title": it.get("title"), "date": it.get("date")}
            elif cat == "havdalah" and not havdalah:
                havdalah = {"title": it.get("title"), "date": it.get("date")}
            elif cat == "parashat" and not parasha:
                parasha = it.get("hebrew") or it.get("title")
        
        # תאריך עברי היום
        today_url = "https://www.hebcal.com/converter?cfg=json&gy=now"
        try:
            today_data = _get_json(today_url, timeout=5)
            hebrew_date = f"{today_data.get('hd')} ב{today_data.get('hm')} {today_data.get('hy')}"
        except Exception:
            pass

        return {
            "city": city,
            "hebrew_date": hebrew_date,
            "parasha": parasha,
            "candle_lighting": candle_lighting,
            "havdalah": havdalah,
            "summary": f"{hebrew_date or ''} | {parasha or ''} | כניסה: {candle_lighting.get('title') if candle_lighting else 'N/A'} | יציאה: {havdalah.get('title') if havdalah else 'N/A'}"
        }
    except Exception as e:
        return {"error": f"שגיאה בטעינת לוח שנה עברי: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/gov_israel.py vehicle <plate> | company <hp_or_name> | disabled <plate> | shabbat [city]")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "vehicle" and len(sys.argv) > 2:
        print(json.dumps(vehicle_info(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == "company" and len(sys.argv) > 2:
        print(json.dumps(company_info(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == "disabled" and len(sys.argv) > 2:
        print(json.dumps(disabled_badge(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd in ("shabbat", "calendar"):
        city = sys.argv[2] if len(sys.argv) > 2 else "IL-Jerusalem"
        print(json.dumps(jewish_calendar(city), ensure_ascii=False, indent=2))
