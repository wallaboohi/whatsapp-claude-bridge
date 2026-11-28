"""The evening report of the phone (owner 28.11: "תן לי דוח בערב מהתוצאות של המאזין ותמלולים שתפס"). Code only; the bridge sends what this prints.

    python tools/pyenv.py run tools/phone_evening.py [YYYY-MM-DD]

Does, for the day: writes the recordings digest (every kept recording with its full transcript, candidate tasks), purges audio older than 14 days (transcripts stay),
refreshes the inbox journal, and prints ONE short WhatsApp message: what the listener caught, the calls, the photos moved to Y:, the incoming events by channel, the phone's state.
"""
import datetime as dt
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_audio  # noqa: E402
import phone_map  # noqa: E402
import inbox_log  # noqa: E402


def main(day=None):
    day = day or dt.date.today().isoformat()
    try:
        phone_audio.judge_pending() if hasattr(phone_audio, "judge_pending") else None
        dg = phone_audio.digest(day)
        pg = phone_audio.purge()
        import phone_packs
        phone_packs.build(day)  # אריזות הקשר עם סיכום ושורה תחתונה (יקיר 28.11)
        phone_packs.facts(day)  # פענוח לעובדות ובדיקת סתירות (יקיר 28.11)
    except Exception as e:
        dg, pg = {"error": str(e)[:80]}, {}
    try:
        inbox_log.ingest()
        inbox_log.write_day(day)
    except Exception:
        pass
    c = phone_audio.db()
    by = dict(c.execute("SELECT status, COUNT(*) FROM rec WHERE day=? GROUP BY status", (day,)).fetchall())
    kept = c.execute("SELECT COUNT(*), COALESCE(SUM(seconds),0) FROM rec WHERE day=? AND status='transcribed'", (day,)).fetchone()
    calls = c.execute("SELECT COUNT(DISTINCT call_id) FROM rec WHERE day=? AND call_id != '' AND status='transcribed'", (day,)).fetchone()[0]
    top = c.execute("SELECT substr(started,12,5), kind, substr(transcript,1,90) FROM rec WHERE day=? AND status='transcribed' AND length(transcript) > 20 ORDER BY seconds DESC LIMIT 4", (day,)).fetchall()
    L = [f"🌙 *דוח הטלפון — {day}*", "",
         f"🎙️ *המאזין:* נשמרו {kept[0]} קטעי דיבור ({int(kept[1] // 60)} דקות דיבור), נמחקו כרעש {by.get('discarded', 0)}, ריקים {by.get('empty', 0)}. שיחות שהוקלטו: {calls}."]
    if top:
        L.append("הקטעים הארוכים:")
        L += [f"• {hm} ({k}): {t}…" for hm, k, t in top]
    L.append(f"📄 תמלול מלא ומשימות שזוהו: agent/home/phone-audio/{day}.md")
    try:
        import phone_packs
        lean = phone_packs.lean_text(day)
        L.append(lean)
        phone_packs.post(lean)  # הסיכום הרזה גם ליומן הגשר
    except Exception as e:
        L.append(f"🎙️ סיכום רזה: לא נבנה ({str(e)[:50]})")
    try:
        import phone_photos
        ps = phone_photos.status()
        pc = sqlite3.connect(phone_photos.DEST + "/photos_sync.db")
        today = pc.execute("SELECT COUNT(*) FROM photo WHERE substr(copied,1,10)=?", (day,)).fetchone()[0]
        L += ["", f"📸 *תמונות:* היום הועברו ל-Y: {today}; בטלפון נשארו {ps['on_phone']} ({ps['phone_mb']}MB); ממתינות להעתקה {ps['waiting_to_copy']}."]
    except Exception as e:
        L += ["", f"📸 תמונות: לא נבדק ({str(e)[:50]})"]
    ic = inbox_log.con().execute("SELECT channel, COUNT(*) FROM events WHERE day=? GROUP BY channel ORDER BY channel", (day,)).fetchall()
    if ic:
        L += ["", "📥 *נכנס היום:* " + " · ".join(f"{inbox_log.CHANNEL_HE.get(ch, ch.replace('mail:', 'מייל '))} {n}" for ch, n in ic)]
    pr = phone_map.report(day)
    if pr.get("readings"):
        L += ["", f"📱 *מצב הטלפון:* סוללה {pr['battery'][0]}–{pr['battery'][1]}%, חום מעבד מרבי {pr['soc_c_max']}°, adb לא ענה {pr['adb_down']} פעמים"
              + (" · התראות: " + "; ".join(pr["alerts"]) if pr["alerts"] else ".")]
    if pg.get("audio_deleted"):
        L.append(f"🧹 נמחק אודיו ישן (רקע מעל 14 יום, שיחות מעל 30): {pg['audio_deleted']} קבצים; התמלולים נשארו.")
    print("\n".join(L))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
