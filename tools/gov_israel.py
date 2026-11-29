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

_VEH = {
    "main": "053cea08-09bc-40ec-8f7a-156f0677aff3",
    "extra": "0866573c-40cd-4ca8-91d2-9dd2d7a492e5",
    "km": "56063a99-8a3e-4ff4-912e-5966c0279bad",
    "owners": "bb2355dc-9ec7-4f06-9c3f-3344672171da",
    "off_all": "851ecab1-0622-4dbe-a6c7-f950cf82abf9",
    "off_2010": "4e6b9724-4c1e-43f0-909a-154d4cc4e046",
    "off_2000": "ec8cbc34-72e1-4b69-9c48-22821ba0bd6c",
    "inactive": "f6efe89a-fb3d-43a4-bb61-9bf12a9b9099",
    "recall": "36bf1404-0be4-49d2-82dc-2f1ead4a8b93",
    "public": "cf29862d-ca25-4691-84f6-1be60dcb4a1e",
}


def _ds(res_id: str, plate: str, field: str = "mispar_rechev", limit: int = 50) -> List[Dict[str, Any]]:
    """שליפה מדויקת לפי מספר רישוי ממאגר data.gov.il (filters, לא חיפוש חופשי). כשל נרשם כ-_error."""
    flt = urllib.parse.quote(json.dumps({field: int(plate)}))
    url = f"https://data.gov.il/api/3/action/datastore_search?resource_id={res_id}&filters={flt}&limit={limit}"
    try:
        return _get_json(url).get("result", {}).get("records", [])
    except Exception as e:
        return [{"_error": str(e)}]


def _plate_variants(plate: str) -> List[str]:
    """מספרים שונים מהמקורי בספרה אחת פחות או אחת יותר (יקיר 29.11.2026: מספר רישוי עלול להגיע עם ספרה חסרה או מיותרת);
    רק באורך 7-8 ספרות, כי כך נראים מספרי רישוי בישראל."""
    out = set()
    for i in range(len(plate)):
        out.add(plate[:i] + plate[i + 1:])
    for i in range(len(plate) + 1):
        for d in "0123456789":
            out.add(plate[:i] + d + plate[i:])
    out.discard(plate)
    return sorted(v for v in out if len(v) in (7, 8) and not v.startswith("0"))


def _known_plates(plates: List[str]) -> List[str]:
    """אילו מהמספרים קיימים במאגר הפעילים או הלא-פעילים (שאילתה אחת לכל מאגר, ערכים מרובים)."""
    from concurrent.futures import ThreadPoolExecutor
    found = set()

    def one(key):
        flt = urllib.parse.quote(json.dumps({"mispar_rechev": [int(p) for p in plates]}))
        url = f"https://data.gov.il/api/3/action/datastore_search?resource_id={_VEH[key]}&filters={flt}&limit=200"
        try:
            return [str(r.get("mispar_rechev")) for r in _get_json(url).get("result", {}).get("records", [])]
        except Exception:
            return []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for res in ex.map(one, ("main", "off_all", "inactive")):
            found.update(res)
    return sorted(found)


def vehicle_info(plate: str, _near: bool = False) -> Dict[str, Any]:
    """כל הפרטים הפומביים על רכב לפי מספר רישוי, תמיד כולם (יקיר 28.11.2026):
    מפרט ורישוי, בעלות נוכחית ובעלויות קודמות (סוג בעלות ותאריך, בלי שם בעלים: אינו במאגרים פתוחים),
    ק"מ בטסט האחרון, שינויי מבנה/גפ"מ/צבע/צמיגים, ירידה מהכביש וביטול סופי, ריקול פתוח, תו נכה,
    גרירה ותקני צמיג, רכב ציבורי.

    Args:
        plate: מספר רכב (ספרות בלבד או עם מקפים)
    """
    from concurrent.futures import ThreadPoolExecutor
    clean_plate = re.sub(r"\D", "", str(plate))
    if not clean_plate:
        return {"error": "מספר רכב לא תקין"}
    jobs = {
        "main": (_VEH["main"], "mispar_rechev"),
        "extra": (_VEH["extra"], "mispar_rechev"),
        "km": (_VEH["km"], "mispar_rechev"),
        "owners": (_VEH["owners"], "mispar_rechev"),
        "off_all": (_VEH["off_all"], "mispar_rechev"),
        "off_2010": (_VEH["off_2010"], "mispar_rechev"),
        "off_2000": (_VEH["off_2000"], "mispar_rechev"),
        "inactive": (_VEH["inactive"], "mispar_rechev"),
        "recall": (_VEH["recall"], "MISPAR_RECHEV"),
        "public": (_VEH["public"], "mispar_rechev"),
    }
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {k: ex.submit(_ds, rid, clean_plate, fld) for k, (rid, fld) in jobs.items()}
        res = {k: f.result() for k, f in futs.items()}
    errors = [k for k, v in res.items() if v and "_error" in v[0]]
    for k in errors:
        res[k] = []

    main = (res["main"] or [None])[0]
    off = (res["off_all"] or res["off_2010"] or res["off_2000"] or [None])[0]
    inact = (res["inactive"] or [None])[0]
    base = main or off or inact
    if not base:
        out = {"found": False, "plate": clean_plate, "message": "רכב לא נמצא במאגרי הרישוי (פעילים, לא פעילים, ירדו מהכביש)"}
        if not _near:
            near = _known_plates(_plate_variants(clean_plate))
            if len(near) == 1:  # ספרה אחת חסרה/מיותרת ויש רק מספר אחד קרוב: מחזירים את פרטיו עם סימון שזה לא המספר שנמסר
                r = vehicle_info(near[0], _near=True)
                r["searched_plate"] = clean_plate
                r["note"] = f"המספר {clean_plate} לא נמצא; נמצא מספר קרוב אחד (ספרה אחת שונה): {near[0]}. לאמת מול המבקש."
                return r
            if near:
                out["near_plates"] = near
                out["message"] += "; מספרים קרובים בספרה אחת (חסרה או מיותרת): " + ", ".join(near)
        if errors:
            out["incomplete_sources"] = errors
        return out

    status = "פעיל ברישוי" if main else ("ירד מהכביש / ביטול סופי" if off else "לא פעיל")
    disabled_check = disabled_badge(clean_plate)
    has_tag = disabled_check.get("has_badge", False)
    extra = (res["extra"] or [{}])[0]
    km_rows = res["km"]
    owners = sorted(res["owners"], key=lambda r: str(r.get("baalut_dt", "")))
    out = {
        "found": True,
        "plate": clean_plate,
        "status": status,
        "manufacturer": base.get("tozeret_nm", ""),
        "model": base.get("degem_nm", ""),
        "commercial_name": base.get("kinuy_mishari", ""),
        "year": base.get("shnat_yitzur", ""),
        "trim_level": base.get("ramat_gimur", ""),
        "fuel_type": base.get("sug_delek_nm", ""),
        "color": base.get("tzeva_rechev", ""),
        "chassis": base.get("misgeret", ""),
        "engine_model": base.get("degem_manoa", ""),
        "first_on_road": base.get("moed_aliya_lakvish", ""),
        "ownership": base.get("baalut", ""),
        "last_test": base.get("mivchan_acharon_dt", ""),
        "test_expiry": base.get("tokef_dt", ""),
        "safety_level": base.get("ramat_eivzur_betihuty", ""),
        "front_tire": base.get("zmig_kidmi", ""),
        "rear_tire": base.get("zmig_ahori", ""),
        "registration_instruction": base.get("horaat_rishum", ""),
        "towing": extra.get("grira_nm", ""),
        "ownership_history": [
            {"date": r.get("baalut_dt", ""), "type": r.get("baalut", "")} for r in owners
        ],
        "km_at_last_test": (km_rows[0].get("kilometer_test_aharon") if km_rows else None),
        "first_registration": (km_rows[0].get("rishum_rishon_dt") if km_rows else None),
        "origin": (km_rows[0].get("mkoriut_nm") if km_rows else None),
        "changes": ({
            "structure": km_rows[0].get("shinui_mivne_ind"), "lpg": km_rows[0].get("gapam_ind"),
            "color": km_rows[0].get("shnui_zeva_ind"), "tires": km_rows[0].get("shinui_zmig_ind"),
        } if km_rows else None),
        "off_road": ({"cancel_date": off.get("bitul_dt", ""), "total_weight": off.get("mishkal_kolel", "")} if off else None),
        "open_recalls": [
            {"id": r.get("RECALL_ID"), "type": r.get("SUG_RECALL"), "defect": r.get("TEUR_TAKALA"),
             "opened": r.get("TAARICH_PTICHA")} for r in res["recall"]
        ],
        "public_vehicle": ({k: v for k, v in res["public"][0].items() if k != "_id"} if res["public"] else None),
        "has_disabled_badge": has_tag,
        "disabled_badge_details": disabled_check if has_tag else None,
        "owner_name": "לא זמין: שם בעלים אינו במאגרים הפתוחים (רק סוג בעלות); דוח בעלות ניתן לבעל הרכב עצמו באזור האישי ב-gov.il",
    }
    if errors:
        out["incomplete_sources"] = errors
    return out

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
