"""פרטי רכב לפי לוחית רישוי מהמאגר הציבורי של משרד התחבורה (data.gov.il).

שימוש: python tools/plate_lookup.py 876-16-402
"""
import json
import re
import sys
import urllib.parse
import urllib.request

API = "https://data.gov.il/api/3/action/datastore_search"
MAIN = "053cea08-09bc-40ec-8f7a-156f0677aff3"   # כלי רכב פרטיים ומסחריים
TIRES = "0866573c-40cd-4ca8-91d2-9dd2d7a492e5"  # צמיגים וגרירה

FIELDS = [
    ("kinuy_mishari", "דגם"), ("tozeret_nm", "יצרן"), ("ramat_gimur", "רמת גימור"),
    ("shnat_yitzur", "שנת ייצור"), ("moed_aliya_lakvish", "עלייה לכביש"),
    ("tzeva_rechev", "צבע"), ("sug_delek_nm", "דלק"), ("degem_manoa", "מנוע"),
    ("baalut", "בעלות"), ("mivchan_acharon_dt", "טסט אחרון"), ("tokef_dt", "תוקף רישיון"),
    ("zmig_kidmi", "צמיגים"), ("misgeret", "שלדה"), ("grira_nm", "גרירה"),
]


def fetch(resource, plate):
    q = urllib.parse.urlencode({"resource_id": resource, "filters": json.dumps({"mispar_rechev": int(plate)})})
    with urllib.request.urlopen(f"{API}?{q}", timeout=30) as r:
        return json.load(r).get("result", {}).get("records", [])


def lookup(plate):
    plate = re.sub(r"\D", "", plate)
    rec = {}
    for res in (MAIN, TIRES):
        rows = fetch(res, plate)
        if rows:
            rec.update(rows[0])
    return plate, rec


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: plate_lookup.py <plate>")
    plate, rec = lookup(sys.argv[1])
    if not rec:
        print(f"לוחית {plate}: לא נמצאה במאגר משרד התחבורה")
        return
    print(f"לוחית {plate} (מקור: data.gov.il, משרד התחבורה)")
    for k, he in FIELDS:
        if rec.get(k) not in (None, ""):
            print(f"{he}: {rec[k]}")


if __name__ == "__main__":
    main()
