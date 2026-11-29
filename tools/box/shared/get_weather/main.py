"""Weather now + forecast for any place (owner 23.11 22:30: OpenCode did not know the bridge has weather; the first version of this
tool, saved by Kilo on 22.11, never worked — wttr.in "format=3j" is not JSON and a name with a space broke the URL; the old file is
in Y:/YB-bridge-memory/_recycle/shared-tools-2026-11-23). Open-Meteo, no key. The place may be in Hebrew or English.

Arguments as JSON on stdin (the bridge's own-tool contract): {"location": "תל אביב", "days": 3}
From the command line: python main.py "Tel Aviv" 3"""
import json
import sys
import urllib.parse
import urllib.request

CODES = {0: "בהיר", 1: "בהיר ברובו", 2: "מעונן חלקית", 3: "מעונן", 45: "ערפל", 48: "ערפל קופא", 51: "טפטוף קל", 53: "טפטוף",
         55: "טפטוף חזק", 61: "גשם קל", 63: "גשם", 65: "גשם חזק", 71: "שלג קל", 73: "שלג", 75: "שלג כבד", 80: "ממטרים קלים",
         81: "ממטרים", 82: "ממטרים חזקים", 95: "סופת רעמים", 96: "סופת רעמים וברד", 99: "סופת רעמים וברד כבד"}


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "YB-bridge"}), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def place(name):
    for lang in ("he", "en"):
        q = urllib.parse.urlencode({"name": name, "count": 1, "language": lang, "format": "json"})
        res = (_get("https://geocoding-api.open-meteo.com/v1/search?" + q).get("results") or [])
        if res:
            return res[0]
    return None


def get_weather(location, days=3):
    p = place(location)
    if not p:
        return {"error": f"המקום לא נמצא: {location}"}
    q = urllib.parse.urlencode({
        "latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto", "forecast_days": max(1, min(int(days), 7)),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,cloud_cover",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,uv_index_max,wind_speed_10m_max"})
    w = _get("https://api.open-meteo.com/v1/forecast?" + q)
    c, d = w.get("current") or {}, w.get("daily") or {}
    out = {"place": ", ".join(x for x in (p.get("name"), p.get("admin1"), p.get("country")) if x), "source": "Open-Meteo",
           "now": {"time": c.get("time"), "מצב": CODES.get(c.get("weather_code"), c.get("weather_code")), "טמפרטורה": c.get("temperature_2m"),
                   "מורגשת": c.get("apparent_temperature"), "לחות %": c.get("relative_humidity_2m"), "משקעים מ\"מ": c.get("precipitation"),
                   "רוח קמ\"ש": c.get("wind_speed_10m"), "עננות %": c.get("cloud_cover")},
           "days": []}
    for i, day in enumerate(d.get("time") or []):
        out["days"].append({"date": day, "מצב": CODES.get(d["weather_code"][i], d["weather_code"][i]), "מינימום": d["temperature_2m_min"][i],
                            "מקסימום": d["temperature_2m_max"][i], "סיכוי גשם %": d["precipitation_probability_max"][i],
                            "משקעים מ\"מ": d["precipitation_sum"][i], "UV": d["uv_index_max"][i], "רוח מקסימלית קמ\"ש": d["wind_speed_10m_max"][i]})
    return out


if __name__ == "__main__":
    # owner 29.11: a pipe on Windows is not UTF-8 by default: the Hebrew place name arrived garbled and the answer went out garbled
    # ("encoding error"); stdin is read as UTF-8 and the answer is ASCII-escaped JSON, which any reader decodes the same way
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass
    args = {}
    if len(sys.argv) > 1:
        args = {"location": sys.argv[1], "days": int(sys.argv[2]) if len(sys.argv) > 2 else 3}
    else:
        try:
            args = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            args = {}
    try:
        res = get_weather(args.get("location") or "Tel Aviv", args.get("days") or 3)
    except Exception as e:
        res = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
    print(json.dumps(res, ensure_ascii=True))
