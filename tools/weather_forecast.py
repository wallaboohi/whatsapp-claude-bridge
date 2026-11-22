"""Owner 22.11.2026 14:20: daily forecast message for Moshav Argaman (Jordan Valley), bars per parameter.
    uv run --no-project python -X utf8 tools/weather_forecast.py   (prints the message; wttr.in gives 3 days)"""
import json, math, os, sys, urllib.request
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "agent"))
import progress_bars as pb  # noqa: E402

LAT, LON = 32.09, 35.43   # Moshav Argaman
ELEVATION_M = -200        # approx.; sea-level pressure -> local absolute pressure
W = 10
DAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def cells(frac, colors, empty="⬜", width=W):
    n = max(0, min(width, int(round(frac * width))))
    return "".join(colors[min(len(colors) - 1, i * len(colors) // width)] for i in range(n)) + empty * (width - n)


def bar_temp(c):  # cold -> hot gradient, scale 0..45C
    return "[" + cells(c / 45, ["🟦", "🟦", "🟩", "🟩", "🟨", "🟨", "🟧", "🟧", "🟥", "🟥"]) + "]"


def bar_uv(u):    # WHO scale, 0..11+
    return "[" + cells(u / 11, ["🟩", "🟩", "🟨", "🟨", "🟧", "🟧", "🟥", "🟥", "🟪", "🟪"]) + "]"


def bar_pressure(kpa):  # dot on a track, 95..110 kPa
    n = max(0, min(W - 1, int((kpa - 95) / 15 * W)))
    return "".join("🔘" if i == n else "▫️" for i in range(W))


def hhmm(s):
    return datetime.strptime(s.strip(), "%I:%M %p")


def sun_arc(rise, sett, now=None):
    r, s = hhmm(rise), hhmm(sett)
    span = (s - r).total_seconds()
    if now is None:
        return "🌅 " + "▰" * W + " 🌇"
    t = (datetime.strptime(now, "%H:%M") - r).total_seconds()
    n = max(0, min(W - 1, int(t / span * W))) if 0 <= t <= span else None
    if n is None:
        return "🌅 " + "▱" * W + " 🌇" if t < 0 else "🌅 " + "▰" * W + " 🌇"
    return "🌅 " + "▰" * n + "☀️" + "▱" * (W - n - 1) + " 🌇"


def fetch():
    url = f"https://wttr.in/{LAT},{LON}?format=j1&lang=he"
    return json.loads(urllib.request.urlopen(url, timeout=40).read().decode())


def avg(day, key):
    v = [float(h[key]) for h in day["hourly"]]
    return sum(v) / len(v)


def local_kpa(hpa):
    return hpa / 10 * math.exp(-ELEVATION_M / 8434)


def day_block(d, cur=None):
    dt = datetime.strptime(d["date"], "%Y-%m-%d")
    name = ("היום, " if cur else "") + f"יום {DAYS_HE[dt.weekday()]} {dt.day}.{dt.month}"
    desc = (cur or d["hourly"][4]).get("lang_he", [{"value": ""}])[0]["value"]
    avg_t, feel = float(d["avgtempC"]), avg(d, "FeelsLikeC")
    out = [f"📅 *{name}* · {desc}"]
    t_line = f"🌡️ *טמפרטורה*"
    out.append(t_line)
    if cur:
        out.append(f"{bar_temp(float(cur['temp_C']))} {cur['temp_C']}° עכשיו · ממוצע יומי {avg_t:.0f}°")
    else:
        out.append(f"{bar_temp(avg_t)} ממוצע יומי {avg_t:.0f}° ({d['mintempC']}°–{d['maxtempC']}°)")
    out += ["🥵 *טמפרטורה מורגשת*"]
    if cur:
        out.append(f"{bar_temp(float(cur['FeelsLikeC']))} {cur['FeelsLikeC']}° עכשיו · ממוצע יומי {feel:.0f}°")
    else:
        out.append(f"{bar_temp(feel)} ממוצע יומי {feel:.0f}°")
    cloud = float(cur["cloudcover"]) if cur else avg(d, "cloudcover")
    out += ["☁️ *כיסוי עננים*", f"{pb.render('br_shade', cloud, W)} {cloud:.0f}%"]
    rain = max(float(h["chanceofrain"]) for h in d["hourly"])
    out += ["🌧️ *סיכוי לגשם*", f"{pb.render('sq_blue', rain, W)} {rain:.0f}%"]
    mm = sum(float(h["precipMM"]) for h in d["hourly"])
    if mm > 0:
        out += ["💦 *כמות משקעים*", f"{pb.render('sq_blue', min(100, mm / 20 * 100), W)} {mm:.1f} מ\"מ"]
    uv, sun = float(d["uvIndex"]), float(d["sunHour"])
    out += ["☀️ *מדד UV ושעות שמש*", f"{bar_uv(uv)} UV {uv:.0f}",
            f"{pb.render('sq_yellow', sun / 12 * 100, W)} {sun:.1f} שעות שמש"]
    a = d["astronomy"][0]
    now = datetime.now().strftime("%H:%M") if cur else None
    rise, sett = a["sunrise"], a["sunset"]
    out += ["🌅 *זריחה ושקיעה*", f"{sun_arc(rise, sett, now)}",
            f"{hhmm(rise).strftime('%H:%M')} זריחה · {hhmm(sett).strftime('%H:%M')} שקיעה"]
    kpa = local_kpa(float(cur["pressure"]) if cur else avg(d, "pressure"))
    out += ["🧭 *לחץ אוויר (מוחלט, מקומי)*", f"{bar_pressure(kpa)} {kpa:.1f} kPa"]
    vis = float(cur["visibility"]) if cur else avg(d, "visibility")
    out += ["👁️ *ראות*", f"{pb.render('br_thin', min(100, vis / 10 * 100), W)} {vis:.0f} ק\"מ"]
    return "\n".join(out)


def build(data=None):
    data = data or fetch()
    cur = data["current_condition"][0]
    head = "🌤️ *תחזית מושב ארגמן · בקעת הירדן*\n✦━━━━━━━━━━━━━━✦"
    blocks = [day_block(d, cur if i == 0 else None) for i, d in enumerate(data["weather"])]
    return head + "\n" + "\n\n".join(blocks) + "\n\n_מקור: wttr.in (WorldWeatherOnline); לחץ מותאם לגובה האזור._"


if __name__ == "__main__":
    print(build())
