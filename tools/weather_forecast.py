"""Owner 22.11.2026 14:25: daily forecast for Argaman (Jordan Valley), 3 days (today + 2), 7-cell bars, Open-Meteo.
    uv run --no-project python -X utf8 tools/weather_forecast.py   (prints the message)"""
import json, math, os, sys, urllib.request
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
import progress_bars as pb  # noqa: E402

LAT, LON = 32.09, 35.43   # Argaman
ELEVATION_M = -200        # approx.; Open-Meteo then returns the local absolute pressure
W = 7
DAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def cells(frac, colors, empty="⬜", width=W):
    n = max(0, min(width, int(round(frac * width))))
    return "".join(colors[min(len(colors) - 1, i * len(colors) // width)] for i in range(n)) + empty * (width - n)


def bar_temp(c):  # cold -> hot gradient, scale 0..45C
    return "[" + cells(c / 45, ["🟦", "🟩", "🟨", "🟨", "🟧", "🟥", "🟥"]) + "]"


def bar_uv(u):    # WHO scale, 0..11+
    return "[" + cells(u / 11, ["🟩", "🟩", "🟨", "🟧", "🟧", "🟥", "🟪"]) + "]"


def bar_pressure(kpa):  # dot on a track, 95..110 kPa
    n = max(0, min(W - 1, int((kpa - 95) / 15 * W)))
    return "".join("🔘" if i == n else "▫️" for i in range(W))




def sun_arc(rise, sett, now=None):
    r, s = datetime.fromisoformat(rise), datetime.fromisoformat(sett)
    if now is None:
        return "🌅 " + "▰" * W + " 🌇"
    t = (now - r).total_seconds()
    if t < 0:
        return "🌅 " + "▱" * W + " 🌇"
    if t > (s - r).total_seconds():
        return "🌅 " + "▰" * W + " 🌇"
    n = min(W - 1, int(t / (s - r).total_seconds() * W))
    return "🌅 " + "▰" * n + "☀️" + "▱" * (W - n - 1) + " 🌇"


CODES = {0: "בהיר", 1: "בהיר ברובו", 2: "מעונן חלקית", 3: "מעונן", 45: "ערפל", 48: "ערפל", 51: "טפטוף", 53: "טפטוף",
         55: "טפטוף", 61: "גשם קל", 63: "גשם", 65: "גשם חזק", 80: "ממטרים", 81: "ממטרים", 82: "ממטרים חזקים",
         95: "סופת רעמים", 96: "סופת רעמים וברד", 99: "סופת רעמים וברד"}


def fetch():
    q = ("current=temperature_2m,apparent_temperature,cloud_cover,surface_pressure,wind_speed_10m,relative_humidity_2m"
         "&daily=weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,"
         "precipitation_probability_max,precipitation_sum,uv_index_max,sunshine_duration,sunrise,sunset,cloud_cover_mean"
         "&hourly=visibility,surface_pressure,cloud_cover&forecast_days=3&timezone=Asia%2FJerusalem"
         f"&latitude={LAT}&longitude={LON}&elevation={ELEVATION_M}")
    return json.loads(urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + q, timeout=40).read().decode())


def day_avg(h, key, date):
    v = [x for t, x in zip(h["time"], h[key]) if t.startswith(date) and x is not None]
    return sum(v) / len(v)


def day_block(data, i):
    d, h, cur = data["daily"], data["hourly"], data["current"] if i == 0 else None
    date = d["time"][i]
    dt = datetime.strptime(date, "%Y-%m-%d")
    name = ("היום, " if cur else "") + f"יום {DAYS_HE[dt.weekday()]} {dt.day}.{dt.month}"
    tmax, tmin = d["temperature_2m_max"][i], d["temperature_2m_min"][i]
    out = [f"📅 *{name}* · {CODES.get(d['weather_code'][i], '')}", "🌡️ *טמפרטורה*"]
    mid = (tmax + tmin) / 2
    if cur:
        out.append(f"{bar_temp(cur['temperature_2m'])} {cur['temperature_2m']:.0f}° עכשיו · {tmin:.0f}°–{tmax:.0f}°")
    else:
        out.append(f"{bar_temp(mid)} {tmin:.0f}°–{tmax:.0f}°")
    out.append("🥵 *טמפרטורה מורגשת*")
    fmax, fmin = d["apparent_temperature_max"][i], d["apparent_temperature_min"][i]
    if cur:
        out.append(f"{bar_temp(cur['apparent_temperature'])} {cur['apparent_temperature']:.0f}° עכשיו · {fmin:.0f}°–{fmax:.0f}°")
    else:
        out.append(f"{bar_temp((fmax + fmin) / 2)} {fmin:.0f}°–{fmax:.0f}°")
    cloud = cur["cloud_cover"] if cur else d["cloud_cover_mean"][i]
    out += ["☁️ *כיסוי עננים*", f"{pb.render('br_shade', cloud, W)} {cloud:.0f}%"]
    rain = d["precipitation_probability_max"][i] or 0
    out += ["🌧️ *סיכוי לגשם*", f"{pb.render('sq_blue', rain, W)} {rain:.0f}%"]
    mm = d["precipitation_sum"][i] or 0
    if mm > 0:
        out += ["💦 *כמות משקעים*", f"{pb.render('sq_blue', min(100, mm / 20 * 100), W)} {mm:.1f} מ\"מ"]
    uv, sun = d["uv_index_max"][i], d["sunshine_duration"][i] / 3600
    out += ["☀️ *מדד UV ושעות שמש*", f"{bar_uv(uv)} UV {uv:.0f}",
            f"{pb.render('sq_yellow', sun / 12 * 100, W)} {sun:.1f} שעות שמש"]
    rise, sett = d["sunrise"][i], d["sunset"][i]
    out += ["🌅 *זריחה ושקיעה*", sun_arc(rise, sett, datetime.now() if cur else None),
            f"{rise[11:16]} זריחה · {sett[11:16]} שקיעה"]
    kpa = (cur["surface_pressure"] if cur else day_avg(h, "surface_pressure", date)) / 10
    out += ["🧭 *לחץ אוויר (מוחלט, מקומי)*", f"{bar_pressure(kpa)} {kpa:.1f} kPa"]
    vis = day_avg(h, "visibility", date) / 1000
    out += ["👁️ *ראות*", f"{pb.render('br_thin', min(100, vis / 10 * 100), W)} {vis:.0f} ק\"מ"]
    return "\n".join(out)


def build(data=None):
    data = data or fetch()
    head = "🌤️ *תחזית ארגמן · בקעת הירדן*\n✦━━━━━━━━━━━━━━✦"
    blocks = [day_block(data, i) for i in range(3)]
    return head + "\n" + "\n\n".join(blocks) + "\n\n_מקור: Open-Meteo (נתוני תחזית ישירים, לחץ מותאם לגובה ארגמן)._"


if __name__ == "__main__":
    print(build())
