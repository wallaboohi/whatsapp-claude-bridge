"""Owner 22.11.2026 14:25: daily forecast for Argaman (Jordan Valley), 3 days (today + 2), 7-cell bars, Open-Meteo.
Owner 24.11: "the weather automation is messy — an editor with WhatsApp's view is the solution": the whole message is a DESIGN (header,
the day title, every section with its title, line, bar and on/off, the footer, days, width, place) — edited in the automation editor
(<<YB_HOME_FWD>>/ppe-tracker/automation_editor.py, tab 🌤️) and kept in segment_d.json weather.design. DESIGN below is the default (the
look of 22.11); a saved design is merged over it, so a missing key never breaks the message. Bars: the catalog agent/progress_bars.json.
    uv run --no-project python -X utf8 tools/weather_forecast.py   (prints the message with the saved design)"""
import copy, json, os, sys, urllib.request
from datetime import datetime
import re
NL, RLM = chr(10), chr(0x200F)
SEP = "━━━━━━━━━━━━━━"  # owner 25.11: a line above each day, between days, and after the last day (the width is now D["line_width"], see sep())


def sep(D):
    """The separator line with the diamonds at both ends, as wide as a message line minus 2 characters (owner 24.11, line_width = characters of a WhatsApp line on the phone)."""
    n = max(6, int(D.get("line_width") or 32) - 2)
    return "✦" + "━" * (n - 2) + "✦"


_HEB = {}


def hebrew_date(iso):
    """The Hebrew date of a Gregorian day ("י״ח בכסלו תשפ״ז"), from hebcal's converter, without niqqud; cached in memory and on disk; "" when unreachable."""
    if iso in _HEB:
        return _HEB[iso]
    path = os.path.join(ROOT, "agent", "hebdate_cache.json")
    try:
        cache = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if iso not in cache:
        try:
            y, m, d = iso.split("-")
            u = f"https://www.hebcal.com/converter?cfg=json&gy={int(y)}&gm={int(m)}&gd={int(d)}&g2h=1"
            h = json.loads(urllib.request.urlopen(u, timeout=15).read().decode()).get("hebrew", "")
            cache[iso] = re.sub("[֑-ׇ]", "", h)
            json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:  # noqa: BLE001
            cache[iso] = ""
    _HEB[iso] = cache.get(iso, "")
    return _HEB[iso]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
import progress_bars as pb  # noqa: E402

SETTINGS = os.path.join(os.path.dirname(ROOT), "ppe-tracker", "segment_d.json")
DAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]

# each section: its value and the scale of its bar (0..100%) are code; everything you see is the design
# variables: {bar} the bar · {now} {min} {max} {value} {mm} {uv} {hours} {rise} {set} {kpa} {km} · day title: {day} {cond}
DESIGN = {
    "place": {"name": "ארגמן", "lat": 32.09, "lon": 35.43, "elevation": -200},
    "days": 3, "width": 7, "mode": "smart", "line_width": 32, "blend": True,  # owner 24.11: separator = line width - 2; blend = the average of Open-Meteo and MET Norway (named in {sources})
    # owner 24.11 23:06: show only what is unusual — an absolute extreme OR a sharp change vs the previous day; nothing for "zero/normal"
    "smart": {"rain_pct": 30, "uv": 8, "wind": 35, "hot": 38, "cold": 6, "feels_gap": 4, "vis_km": 5, "hum_low": 20, "hum_high": 85,
              "d_temp": 6, "d_pressure": 0.6, "d_wind": 20, "d_hum": 30},
    "header": "🌤️ *תחזית ארגמן · בקעת הירדן*\nמקור: {sources}\n{sep}",
    "day_title": "📅 *{day}*\n{heb}\n{cond}",
    "footer": "_נתוני תחזית נכון לרגע השליחה · לחץ אוויר מותאם לגובה ארגמן._",
    "sections": [
        # owner 24.11: the parameter's name is plain, the bold is on the shown data; feels-like has the same bar as temperature; cloud has a full-line bar (width = line_width - 4, with the brackets: line - 2)
        {"id": "temp", "on": True, "bar": "br_temp", "title": "🌡️ טמפרטורה", "line_today": "{bar} עכשיו *{now}°*\nמינימום *{min}°* · מקסימום *{max}°*", "line": "{bar} *{min}°* עד *{max}°*"},
        {"id": "feels", "on": True, "bar": "br_temp", "title": "🥵 טמפרטורה מורגשת", "line_today": "{bar} עכשיו *{now}°*\nמינימום *{min}°* · מקסימום *{max}°*", "line": "{bar} *{min}°* עד *{max}°*"},
        {"id": "cloud", "on": True, "bar": "br_shade", "width": "full", "title": "☁️ כיסוי עננים: *{value}%*", "line": "{bar}"},
        {"id": "rain", "on": True, "bar": "sq_blue", "title": "🌧️ סיכוי לגשם", "line": "{bar} *{value}%*"},
        {"id": "mm", "on": True, "bar": "sq_blue", "title": "💦 כמות משקעים", "line": "{bar} *{mm}* מ\"מ"},
        {"id": "uv", "on": True, "bar": "br_uv", "title": "☀️ מדד UV ושעות שמש", "line": "{bar} UV *{uv}*"},
        {"id": "sunhours", "on": True, "bar": "sq_yellow", "title": "", "line": "{bar} *{hours}* שעות שמש"},
        {"id": "sun", "on": True, "bar": "sun_arc", "title": "🌅 זריחה ושקיעה", "line": "{bar}\n*{rise}* זריחה · *{set}* שקיעה"},
        {"id": "pressure", "on": True, "bar": "pressure_dot", "title": "🧭 לחץ אוויר (מוחלט, מקומי)", "line": "{bar} *{kpa}* kPa"},
        {"id": "visibility", "on": True, "bar": "br_thin", "title": "👁️ ראות", "line": "{bar} *{km}* ק\"מ"},
        {"id": "wind", "on": False, "bar": "wind_dot", "title": "💨 רוח", "line": "{bar} *{value}* קמ\"ש"},
        {"id": "humidity", "on": False, "bar": "drops", "title": "💧 לחות", "line": "{bar} *{value}%*"},
    ],
}
CODES = {0: "בהיר", 1: "בהיר ברובו", 2: "מעונן חלקית", 3: "מעונן", 45: "ערפל", 48: "ערפל", 51: "טפטוף", 53: "טפטוף",
         55: "טפטוף", 61: "גשם קל", 63: "גשם", 65: "גשם חזק", 80: "ממטרים", 81: "ממטרים", 82: "ממטרים חזקים",
         95: "סופת רעמים", 96: "סופת רעמים וברד", 99: "סופת רעמים וברד"}


def design(saved=None):
    """The default design with the saved one over it (sections by id; a section only in the default stays, off or on as it is)."""
    if saved is None:
        try:
            saved = (json.load(open(SETTINGS, encoding="utf-8")).get("weather") or {}).get("design") or {}
        except (OSError, ValueError):
            saved = {}
    d = copy.deepcopy(DESIGN)
    for k, v in (saved or {}).items():
        if k == "sections":
            continue
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            d[k].update(v)
        else:
            d[k] = v
    if saved and saved.get("sections"):
        base = {s["id"]: s for s in d["sections"]}
        order = []
        for s in saved["sections"]:
            merged = dict(base.pop(s.get("id"), {}), **s)
            order.append(merged)
        d["sections"] = order + list(base.values())
    return d


def _fetch_om(D):
    p, days = D["place"], max(1, min(int(D.get("days") or 3), 7))
    q = ("current=temperature_2m,apparent_temperature,cloud_cover,surface_pressure,wind_speed_10m,relative_humidity_2m"
         "&daily=weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,"
         "precipitation_probability_max,precipitation_sum,uv_index_max,sunshine_duration,sunrise,sunset,cloud_cover_mean,"
         "wind_speed_10m_max,relative_humidity_2m_mean"
         f"&hourly=visibility,surface_pressure,cloud_cover&forecast_days={days}&timezone=Asia%2FJerusalem"
         f"&latitude={p['lat']}&longitude={p['lon']}&elevation={p.get('elevation', 0)}")
    return json.loads(urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + q, timeout=40).read().decode())


def _met_norway(D, days):
    """MET Norway locationforecast (a second, independent service) -> {date: {tmax, tmin, hum, cloud, wind}} and the current values; {} when unreachable."""
    p = D["place"]
    u = f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={p['lat']}&lon={p['lon']}&altitude={int(p.get('elevation', 0))}"
    req = urllib.request.Request(u, headers={"User-Agent": "YB-bridge-weather/1.0 (private use)"})
    ts = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())["properties"]["timeseries"]
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Asia/Jerusalem")
    except Exception:  # noqa: BLE001
        tz = None
    rows = []
    for e in ts:
        t = datetime.fromisoformat(e["time"].replace("Z", "+00:00"))
        t = t.astimezone(tz) if tz else t.replace(tzinfo=None) + __import__("datetime").timedelta(hours=2)
        x = e["data"]["instant"]["details"]
        rows.append((t.replace(tzinfo=None), x.get("air_temperature"), x.get("relative_humidity"), x.get("cloud_area_fraction"), (x.get("wind_speed") or 0) * 3.6))
    by = {}
    for t, a, h, c, w in rows:
        by.setdefault(t.strftime("%Y-%m-%d"), []).append((t, a, h, c, w))
    out = {}
    for day, v in by.items():
        if len(v) >= 12 or day == min(by):  # a partial first day still gives the current values below, not a fake max/min
            tt = [r[1] for r in v if r[1] is not None]
            out[day] = {"tmax": max(tt), "tmin": min(tt), "hum": sum(r[2] for r in v) / len(v), "cloud": sum(r[3] for r in v) / len(v),
                        "wind": max(r[4] for r in v), "full": len(v) >= 12}
    now = datetime.now()
    cur = min(rows, key=lambda r: abs((r[0] - now).total_seconds()))
    return out, {"temp": cur[1], "hum": cur[2], "cloud": cur[3], "wind": cur[4]}


def fetch(D):
    """Open-Meteo, and when D["blend"] the average with MET Norway for temperature, humidity, cloud cover and wind (the rest stays Open-Meteo); data["_sources"] names what was used."""
    data = _fetch_om(D)
    data["_sources"] = "Open-Meteo"
    if not D.get("blend", True):
        return data
    try:
        by, cur = _met_norway(D, len(data["daily"]["time"]))
        d = data["daily"]
        for i, day in enumerate(d["time"]):
            m = by.get(day)
            if not m or not m["full"]:
                continue
            for k, mk in (("temperature_2m_max", "tmax"), ("temperature_2m_min", "tmin"), ("relative_humidity_2m_mean", "hum"), ("cloud_cover_mean", "cloud"), ("wind_speed_10m_max", "wind")):
                if d.get(k) and d[k][i] is not None:
                    d[k][i] = (d[k][i] + m[mk]) / 2
        c = data.get("current") or {}
        for k, mk in (("temperature_2m", "temp"), ("relative_humidity_2m", "hum"), ("cloud_cover", "cloud"), ("wind_speed_10m", "wind")):
            if c.get(k) is not None and cur.get(mk) is not None:
                c[k] = (c[k] + cur[mk]) / 2
        data["_sources"] = "ממוצע של Open-Meteo ו-MET Norway"
    except Exception as e:  # noqa: BLE001
        data["_sources"] = "Open-Meteo (MET Norway לא זמין כרגע)"
    return data


def day_avg(h, key, date):
    v = [x for t, x in zip(h["time"], h[key]) if t.startswith(date) and x is not None]
    return sum(v) / len(v) if v else 0


def _values(data, i, sid):
    """(percent of the bar, the variables of the line) for one section of one day; None = nothing to show that day."""
    d, h, cur = data["daily"], data["hourly"], data["current"] if i == 0 else None
    date = d["time"][i]
    g = lambda k: (d.get(k) or [None] * (i + 1))[i]
    if sid in ("temp", "feels"):
        mx, mn = (g("temperature_2m_max"), g("temperature_2m_min")) if sid == "temp" else (g("apparent_temperature_max"), g("apparent_temperature_min"))
        now = cur and cur["temperature_2m" if sid == "temp" else "apparent_temperature"]
        v = now if now is not None else (mx + mn) / 2
        return v / 45 * 100, {"now": f"{now:.0f}" if now is not None else "", "min": f"{mn:.0f}", "max": f"{mx:.0f}"}
    if sid == "cloud":
        v = cur["cloud_cover"] if cur else g("cloud_cover_mean")
        return v, {"value": f"{v:.0f}"}
    if sid == "rain":
        v = g("precipitation_probability_max") or 0
        return v, {"value": f"{v:.0f}"}
    if sid == "mm":
        v = g("precipitation_sum") or 0
        return (min(100, v / 20 * 100), {"mm": f"{v:.1f}"}) if v > 0 else None
    if sid == "uv":
        v = g("uv_index_max") or 0
        return v / 11 * 100, {"uv": f"{v:.0f}"}
    if sid == "sunhours":
        v = (g("sunshine_duration") or 0) / 3600
        return v / 12 * 100, {"hours": f"{v:.1f}"}
    if sid == "sun":
        rise, sett = datetime.fromisoformat(g("sunrise")), datetime.fromisoformat(g("sunset"))
        pct = 100.0
        if cur:
            now = datetime.now()
            pct = 0.0 if now < rise else 100.0 if now > sett else max(1.0, min(99.0, (now - rise) / (sett - rise) * 100))
        return pct, {"rise": g("sunrise")[11:16], "set": g("sunset")[11:16]}
    if sid == "pressure":
        kpa = (cur["surface_pressure"] if cur else day_avg(h, "surface_pressure", date)) / 10
        return (kpa - 95) / 15 * 100, {"kpa": f"{kpa:.1f}"}
    if sid == "visibility":
        km = day_avg(h, "visibility", date) / 1000
        return min(100, km / 10 * 100), {"km": f"{km:.0f}"}
    if sid == "wind":
        v = cur["wind_speed_10m"] if cur else (g("wind_speed_10m_max") or 0)
        return min(100, v / 60 * 100), {"value": f"{v:.0f}"}
    if sid == "humidity":
        v = cur["relative_humidity_2m"] if cur else (g("relative_humidity_2m_mean") or 0)
        return v, {"value": f"{v:.0f}"}
    return None


def _fill(t, kw):
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


# הודעה חכמה: כל שורה נוצרת מנוסח שניתן לעריכה בעורך (יקיר 28.11: "אני לא מצליח לערוך את הנכתב"); המשתנים בסוגריים מסולסלים, הבולד על הנתון
SMART_TEXTS = {
    "summary_alert": "⚠️ *שימו לב:* {items}",
    "summary_calm": "🙂 *ימים רגועים, בלי חריגות*",
    "temp": "🌡️ *{min}°* עד *{max}°* · עכשיו *{now}°* · 💧 לחות *{hum}%*",
    "temp_other": "🌡️ *{min}°* עד *{max}°* · 💧 לחות *{hum}%*",
    "sun": "🌅 זריחה *{rise}* · שקיעה *{set}*",
    "rain": "🌧️ גשם: {bar} *{rain}%*{mm_part}",
    "uv": "☀️ קרינה חזקה: UV *{uv}*",
    "wind": "💨 רוח חזקה: עד *{wind}* קמ\"ש",
    "hot": "🔥 חם מאוד: עד *{max}°*",
    "cold": "🥶 קר: עד *{min}°*",
    "feels": "🥵 מורגש כמו *{fmax}°* (בפועל {max}°)",
    "warming": "📈 התחממות: *{diff}°* יותר מהיום הקודם",
    "cooling": "📉 התקררות: *{diff}°* פחות מהיום הקודם",
    "pressure": "🧭 שינוי חד בלחץ האוויר: {dir} של *{diff}* הקטו-פסקל",
    "vis": "🌫️ ראות נמוכה: *{km}* ק\"מ",
}
DESIGN["smart_texts"] = SMART_TEXTS
SMART_LABELS = {
    "summary_alert": ("סיכום החריגות (בראש ההודעה)", "{items} רשימת החריגות והימים"),
    "summary_calm": ("סיכום כשאין חריגות", ""),
    "temp": ("שורת הטמפרטורה של היום", "{min} {max} {now} {hum}"),
    "temp_other": ("שורת הטמפרטורה של שאר הימים", "{min} {max} {hum}"),
    "sun": ("זריחה ושקיעה", "{rise} {set}"),
    "rain": ("חריגה: גשם", "{bar} הפס · {rain} האחוז · {mm_part} כמות המשקעים (אם יש)"),
    "uv": ("חריגה: קרינה חזקה", "{uv}"),
    "wind": ("חריגה: רוח חזקה", "{wind}"),
    "hot": ("חריגה: חום", "{max}"),
    "cold": ("חריגה: קור", "{min}"),
    "feels": ("חריגה: טמפרטורה מורגשת", "{fmax} מורגשת · {max} בפועל"),
    "warming": ("חריגה: התחממות", "{diff}"),
    "cooling": ("חריגה: התקררות", "{diff}"),
    "pressure": ("חריגה: שינוי בלחץ האוויר", "{dir} ירידה/עלייה · {diff}"),
    "vis": ("חריגה: ראות נמוכה", "{km}"),
}


def smart_texts(D):
    x = dict(SMART_TEXTS)
    x.update({k: v for k, v in (D.get("smart_texts") or {}).items() if k in SMART_TEXTS})
    return x


def _lines(text, src):
    """[(שורה, מזהה הכרטיס שממנו היא באה)] — כך המראה בעורך יודע לאיזה שדה לקפוץ בלחיצה על שורה."""
    return [(x, src) for x in str(text).split(NL)]


def day_pairs(data, i, D):
    d = data["daily"]
    dt = datetime.strptime(d["time"][i], "%Y-%m-%d")
    name = ("היום, " if i == 0 else "") + f"יום {DAYS_HE[dt.weekday()]} {dt.day}.{dt.month}"
    title = _fill(D["day_title"], {"day": name, "cond": CODES.get(d["weather_code"][i], ""), "heb": hebrew_date(d["time"][i])})
    out = [(x, "day_title") for x in title.split(NL) if x.strip()]  # בלי שורה ריקה כשהתאריך העברי לא זמין
    return out


def day_block(data, i, D):
    out = day_pairs(data, i, D)
    for s in D["sections"]:
        if not s.get("on", True):
            continue
        got = _values(data, i, s["id"])
        if got is None:
            continue
        pct, kw = got
        line = (s.get("line_today") if i == 0 and s.get("line_today") else s.get("line")) or "{bar}"
        w = s.get("width")
        w = max(4, int(D.get("line_width") or 32) - 4) if w == "full" else int(w or D.get("width") or 7)
        kw["bar"] = pb.render(s.get("bar") or "blocks", pct, w)
        if s.get("title"):
            out += _lines(_fill(s["title"], kw), "sec:" + s["id"])
        out += _lines(_fill(line, kw), "sec:" + s["id"])
    return out


def _metrics(data, i):
    d, h = data["daily"], data["hourly"]
    g = lambda k: (d.get(k) or [None] * (i + 1))[i]
    date = d["time"][i]
    return {"max": g("temperature_2m_max"), "min": g("temperature_2m_min"), "fmax": g("apparent_temperature_max"),
            "rain": g("precipitation_probability_max") or 0, "mm": g("precipitation_sum") or 0, "uv": g("uv_index_max") or 0,
            "wind": g("wind_speed_10m_max") or 0, "hum": g("relative_humidity_2m_mean"),
            "kpa": day_avg(h, "surface_pressure", date) / 10, "vis": day_avg(h, "visibility", date) / 1000}


def notable(data, i, T, X=None):
    """[(תגית לסיכום, שורה, מזהה הנוסח)] — רק קיצוניות או שינוי חד מול היום הקודם; כלום כשהכל רגיל. הנוסח של כל שורה מ-smart_texts."""
    X = X or SMART_TEXTS
    m, prev = _metrics(data, i), (_metrics(data, i - 1) if i else None)
    out = []
    f = lambda sid, **kw: _fill(X[sid], kw)
    if m["rain"] >= T["rain_pct"] or m["mm"] >= 0.5:
        mm = f" · *{m['mm']:.1f}* מ\"מ" if m["mm"] >= 0.5 else ""
        out.append(("גשם", f("rain", bar=pb.render("sq_blue", m["rain"], 7), rain=f"{m['rain']:.0f}", mm_part=mm), "rain"))
    if m["uv"] >= T["uv"]:
        out.append(("קרינה", f("uv", uv=f"{m['uv']:.0f}"), "uv"))
    if m["wind"] >= T["wind"] or (prev and m["wind"] - prev["wind"] >= T["d_wind"]):
        out.append(("רוח", f("wind", wind=f"{m['wind']:.0f}"), "wind"))
    if m["max"] >= T["hot"]:
        out.append(("חום", f("hot", max=f"{m['max']:.0f}"), "hot"))
    elif m["min"] <= T["cold"]:
        out.append(("קור", f("cold", min=f"{m['min']:.0f}"), "cold"))
    elif m["fmax"] is not None and abs(m["fmax"] - m["max"]) >= T["feels_gap"]:
        out.append(("מורגשת", f("feels", fmax=f"{m['fmax']:.0f}", max=f"{m['max']:.0f}"), "feels"))
    if prev and abs(m["max"] - prev["max"]) >= T["d_temp"]:
        up = m["max"] > prev["max"]
        out.append(("שינוי טמפרטורה", f("warming" if up else "cooling", diff=f"{abs(m['max'] - prev['max']):.0f}"), "warming" if up else "cooling"))
    if prev and abs(m["kpa"] - prev["kpa"]) >= T["d_pressure"]:
        out.append(("לחץ", f("pressure", dir="ירידה" if m["kpa"] < prev["kpa"] else "עלייה", diff=f"{abs(m['kpa'] - prev['kpa']) * 10:.0f}"), "pressure"))
    if m["vis"] and m["vis"] < T["vis_km"]:
        out.append(("ראות", f("vis", km=f"{m['vis']:.0f}"), "vis"))
    return out  # הלחות מוצגת תמיד בשורת הטמפרטורה (יקיר 24.11)


def _hf(t, D, data):
    """משתני הכותרת והשורה התחתונה: {sep} הקו המפריד, {sources} מקור הנתונים."""
    return t.replace("{sep}", sep(D)).replace("{sources}", data.get("_sources", "Open-Meteo"))


def smart_pairs(data, D):
    d, T, X = data["daily"], D["smart"], smart_texts(D)
    n = min(int(D.get("days") or 3), len(d["time"]))
    S = sep(D)
    days, tags = [], []
    for i in range(n):
        dt = datetime.strptime(d["time"][i], "%Y-%m-%d")
        dn = f"יום {DAYS_HE[dt.weekday()]}"
        hum = (d.get("relative_humidity_2m_mean") or [None] * (i + 1))[i]
        kw = {"min": f"{d['temperature_2m_min'][i]:.0f}", "max": f"{d['temperature_2m_max'][i]:.0f}", "hum": f"{hum:.0f}" if hum is not None else "—"}
        today = i == 0 and data.get("current")
        if today:
            kw["now"] = f"{data['current']['temperature_2m']:.0f}"
        block = day_pairs(data, i, D) + _lines(_fill(X["temp" if today else "temp_other"], kw), "smart:" + ("temp" if today else "temp_other"))
        for tag, ln, sid in notable(data, i, T, X):
            block += _lines(ln, "smart:" + sid)
            tags.append((tag, dn if i else "היום"))
        days.append(block)
    if tags:
        by = {}
        for tag, day in tags:
            by.setdefault(tag, []).append(day)
        summary = _lines(_fill(X["summary_alert"], {"items": " · ".join(f"{k} ({' ו'.join(v)})" for k, v in by.items())}), "smart:summary_alert")
    else:
        summary = _lines(X["summary_calm"], "smart:summary_calm")
    hd = _hf(D["header"], D, data)
    pairs = _lines(hd, "header") + summary + [("", "")]
    for block in days:
        pairs += [(S, "header")] + block
    pairs += [(S, "header"), ("", "")]
    pairs += _lines(_fill(X["sun"], {"rise": d["sunrise"][0][11:16], "set": d["sunset"][0][11:16]}), "smart:sun")
    if D.get("footer"):
        pairs += _lines(_hf(D["footer"], D, data), "footer")
    return pairs


def full_pairs(data, D):
    n = min(int(D.get("days") or 3), len(data["daily"]["time"]))
    S = sep(D)
    hd = _hf(D["header"], D, data)
    pairs = _lines(hd, "header")
    for i in range(n):
        if not (i == 0 and hd.rstrip().endswith(S)):
            pairs.append((S, "header"))
        pairs += day_block(data, i, D)
    pairs.append((S, "header"))
    if D.get("footer"):
        pairs += _lines(_hf(D["footer"], D, data), "footer")
    return pairs


def build_mapped(data=None, design_override=None):
    """(הטקסט המלא, מערך מזהי כרטיסים באורך מספר השורות). כל שורה מתחילה ב-RLM כדי שכל ההודעה תהיה פסקה אחת מימין לשמאל
    (שורה שהאות הראשונה בה לטינית, כמו "UV 4", התיישרה שמאלה); טווחים במילה עד ולא במקף (המקף מתהפך)."""
    D = design(design_override)
    data = data or fetch(D)
    pairs = smart_pairs(data, D) if D.get("mode", "smart") == "smart" else full_pairs(data, D)
    return NL.join((RLM + ln if ln.strip() else ln) for ln, _ in pairs), [src for _, src in pairs]


def build(data=None, design_override=None):
    return build_mapped(data, design_override)[0]


if __name__ == "__main__":
    print(build())
