"""מאגר חדלות פירעון, פירוק חברות ופשיטות רגל (Official Receiver & Insolvency Checker)
שאילתות חיות מול מאגר הכונס הרשמי של משרד המשפטים (Data.gov.il):
- בדיקת חברות בפירוק לפי שם חברה או ח.פ (סטטוס תיק, תאריך צו פירוק, בית משפט, סיבת סגירה)
- בדיקת תביעות חוב והליכי פשיטת רגל
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

HEADERS = {"User-Agent": "WhatsAppBridge/2.0 (Official Receiver Lookup; Hebrew)"}
LIQUIDATION_RES = "d8715392-287f-49b7-9ae3-f21ec5bf55f3"
DEBT_CLAIMS_RES = "3cb25b2e-a501-4870-86a6-30be8d8e80a5"

def _get_json(url: str, timeout: int = 15) -> Any:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def check_liquidation(query: str, limit: int = 5) -> Dict[str, Any]:
    """בדיקת חברה במאגר חברות בפירוק של הכונס הרשמי.
    
    Args:
        query: שם החברה או מספר ח.פ
    """
    clean_q = query.strip()
    if not clean_q:
        return {"error": "שאילתה ריקה"}

    digits = re.sub(r"\D", "", clean_q)
    filters = {}
    params: Dict[str, Any] = {"resource_id": LIQUIDATION_RES, "limit": limit}

    if len(digits) >= 7:
        # שאילתה לפי מספר ח.פ
        params["q"] = digits
    else:
        params["q"] = clean_q

    url = "https://data.gov.il/api/3/action/datastore_search?" + urllib.parse.urlencode(params)
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])

        if not records:
            return {
                "found": False,
                "query": clean_q,
                "message": "לא נמצאו תיקי פירוק או חדלות פירעון במאגר עבור שאילתה זו (סטטוס תקין)."
            }

        cases = []
        for r in records:
            cases.append({
                "case_id": r.get("מזהה תיק פירוק חברה"),
                "company_name": r.get("שם החברה"),
                "company_id": r.get("מספר זיהוי של החברה"),
                "status": r.get("סטטוס תיק"),
                "court": r.get("בית משפט מחוזי בו מתנהל התיק"),
                "city": r.get("עיר פעילות חברה"),
                "filing_date": r.get("תאריך הגשת הבקשה"),
                "liquidation_order_date": r.get("תאריך קבלת צו פירוק"),
                "closure_date": r.get("תאריך סגירת תיק"),
                "closure_reason": r.get("סיבת סגירה")
            })

        return {
            "found": True,
            "query": clean_q,
            "count": len(cases),
            "cases": cases
        }
    except Exception as e:
        return {"error": f"שגיאה בשאילתת הכונס הרשמי: {str(e)}"}

def check_debt_claims(case_id: int, limit: int = 5) -> Dict[str, Any]:
    """בדיקת תביעות חוב לפי מזהה תיק."""
    params = {
        "resource_id": DEBT_CLAIMS_RES,
        "filters": json.dumps({"מזהה תיק": int(case_id)}, ensure_ascii=False),
        "limit": limit
    }
    url = "https://data.gov.il/api/3/action/datastore_search?" + urllib.parse.urlencode(params)
    try:
        data = _get_json(url)
        records = data.get("result", {}).get("records", [])
        return {
            "found": bool(records),
            "case_id": case_id,
            "count": len(records),
            "claims": records
        }
    except Exception as e:
        return {"error": f"שגיאה בבדיקת תביעות חוב: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/insolvency_check.py check <name_or_id> | claims <case_id>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd in ("check", "search") and len(sys.argv) > 2:
        print(json.dumps(check_liquidation(" ".join(sys.argv[2:])), ensure_ascii=False, indent=2))
    elif cmd == "claims" and len(sys.argv) > 2:
        print(json.dumps(check_debt_claims(int(sys.argv[2])), ensure_ascii=False, indent=2))
