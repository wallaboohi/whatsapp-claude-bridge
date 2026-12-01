"""בדיקות לקריינות והמריע (יקיר 28.11: "לוודא שלא יהיו טעויות בלחיצות הסקריפטים, תאריכים ודברים שכן משתנים שיבנו נכון")."""
import datetime as dt
import os
import sys
import unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import narration as nr  # noqa: E402
import phone_announcer as pa  # noqa: E402


class RenderTests(unittest.TestCase):
    def test_variables_rebuilt_each_time(self):
        a = nr.render("{weekday} {date} {time}", {"weekday": "שבת", "date": "01.01.2027", "time": "10:00"})
        b = nr.render("{weekday} {date} {time}", {"weekday": "ראשון", "date": "02.01.2027", "time": "11:30"})
        self.assertNotEqual(a, b)
        self.assertEqual(b, "ראשון 02.01.2027 11:30")

    def test_unknown_variable_is_an_error_not_silent(self):
        with self.assertRaises(ValueError):
            nr.render("שלום {nobody}", {"date": "x"})

    def test_weekday_names_match_python(self):
        for d, name in ((dt.date(2026, 11, 28), "שבת"), (dt.date(2026, 11, 29), "ראשון"), (dt.date(2026, 11, 30), "שני"), (dt.date(2026, 12, 4), "שישי")):
            self.assertEqual(nr.WEEKDAYS[d.weekday()], name)


class HourlyTests(unittest.TestCase):
    def test_hour_is_round_even_when_late(self):
        v = nr.variables()
        self.assertRegex(v["hour"], r"^\d\d:00$")

    def test_hourly_default_window(self):
        h = nr.load()["hourly"]
        self.assertEqual((h["from"], h["to"]), (5, 17))
        self.assertIn("{hour}", nr.load()["narrations"]["hourly-time"]["template"])


class ComposeTests(unittest.TestCase):
    G = {"mail_personal": 0, "mail_work": 0, "sms": 0, "whatsapp_important": 0, "whatsapp_keywords": 0, "alerts": 0}
    C = {"template_open": "יקיר, "}

    def test_nothing_new_is_silent(self):
        self.assertEqual(pa.compose(dict(self.G), self.C), "")

    def test_singular_and_plural(self):
        one = pa.compose({**self.G, "mail_personal": 1}, self.C)
        many = pa.compose({**self.G, "mail_personal": 3}, self.C)
        self.assertIn("מייל חדש אחד", one)
        self.assertIn("3 מיילים חדשים", many)

    def test_joins_with_vav(self):
        t = pa.compose({**self.G, "mail_personal": 2, "whatsapp_important": 1}, self.C)
        self.assertIn(" וה", t)  # "... בג'ימייל הפרטי והודעת ווצאפ" או "ו" לפני הפריט האחרון
        self.assertTrue(t.endswith("."))


class QuietTests(unittest.TestCase):
    def test_wraps_midnight(self):
        c = {"quiet": "23:00-07:00"}
        at = lambda h, m: dt.datetime(2026, 11, 28, h, m)
        self.assertTrue(pa._quiet(c, at(23, 0)))
        self.assertTrue(pa._quiet(c, at(2, 30)))
        self.assertFalse(pa._quiet(c, at(7, 0)))
        self.assertFalse(pa._quiet(c, at(15, 0)))

    def test_empty_means_never_quiet(self):
        self.assertFalse(pa._quiet({"quiet": ""}, dt.datetime(2026, 11, 28, 3, 0)))


class OrderTests(unittest.TestCase):
    def test_engine_without_key_is_skipped(self):
        c = nr.load()
        order = nr.engine_order(c)
        for e in nr.ENGINES:
            if e["key"] and not nr.has_key(e["id"]):
                self.assertNotIn(e["id"], order)

    def test_patch_order_keeps_every_engine(self):
        c = nr.load()
        saved = list(c["order"])
        try:
            r = nr.patch({"order": ["edge", "gemini"]})
            self.assertEqual(sorted(r["order"]), sorted(nr.DEFAULT_ORDER))
            self.assertEqual(r["order"][:2], ["edge", "gemini"])
        finally:
            nr.patch({"order": saved})




class MailAndFixedTests(unittest.TestCase):
    def test_mail_voice_once_per_5_hours(self):
        import json
        import tempfile
        old = nr.MAIL_STATE
        nr.MAIL_STATE = os.path.join(tempfile.mkdtemp(), "m.json")
        try:
            now = dt.datetime(2026, 11, 29, 12, 0)
            self.assertTrue(nr.mail_voice_allowed(now))
            nr.mail_voice_mark(now)
            self.assertFalse(nr.mail_voice_allowed(now + dt.timedelta(hours=4, minutes=59)))
            self.assertTrue(nr.mail_voice_allowed(now + dt.timedelta(hours=5, minutes=1)))
        finally:
            nr.MAIL_STATE = old

    def test_fixed_recording_beats_cache(self):
        import tempfile
        import tts_server as ts
        d = tempfile.mkdtemp()
        old_c, old_f = ts.CACHE, ts.FIXED
        ts.CACHE, ts.FIXED = d, d + "/fx"
        try:
            os.makedirs(ts.FIXED)
            c = {"gemini_tts_voice": "Kore"}
            p = ts.fixed_path("השעה 09:00.", c)
            open(p, "wb").write(b"x")
            self.assertEqual(ts.fixed_path("השעה 09:00.", {"gemini_tts_voice": "Puck"}) != p, True)
            ts.cfg = lambda: dict(c)
            self.assertEqual(ts.speak("השעה 09:00.", None, None), (p, "gemini-fixed"))
        finally:
            ts.CACHE, ts.FIXED = old_c, old_f


class WalkmanTests(unittest.TestCase):
    def test_title_uses_question_for_answers(self):
        import walkman
        self.assertEqual(walkman.title_for("push", "שאלה: מה השעה. תשובה: עשר."), "מה השעה")
        self.assertEqual(walkman.title_for("hourly-time", "השעה 09:00."), "השעה")

    def test_delivery_is_always_whatsapp(self):
        import walkman
        self.assertEqual(walkman.mode(), "wa")


class SpeedTests(unittest.TestCase):
    def test_stretch_shortens_by_speed(self):
        import tempfile
        import wa_transport as wt
        import walkman
        src = os.path.join(ROOT, "agent", "walkman", "audio", "20261129215733725.ogg")
        if not os.path.exists(src):
            self.skipTest("אין קובץ דוגמה")
        with tempfile.TemporaryDirectory() as d:
            dst = wt.stretch(src, os.path.join(d, "x.ogg"), 1.5)
            self.assertAlmostEqual(walkman.duration_of(dst), walkman.duration_of(src) / 1.5, delta=0.4)


class CallSafetyTests(unittest.TestCase):
    """יקיר 1.12: הגשר לא נוגע במסך ולא מקריא בזמן שיחה."""

    def test_unlock_does_not_touch_screen_during_call(self):
        import phone_access as pa
        calls = []
        orig = (pa.adb, pa.wake, pa.in_call, pa.screen)
        try:
            pa.adb = lambda *a, **k: (calls.append(a), (0, ""))[1]
            pa.wake = lambda: {"answers": True, "awake": True, "locked": True, "focus": "x"}
            pa.in_call = lambda: True
            r = pa.unlock()
        finally:
            pa.adb, pa.wake, pa.in_call, pa.screen = orig
        self.assertFalse(r["ok"])
        self.assertTrue(r.get("in_call"))
        self.assertFalse([c for c in calls if "swipe" in " ".join(map(str, c)) or "motionevent" in " ".join(map(str, c))])

    def test_termux_up_skips_during_call(self):
        import phone_access as pa
        orig = pa.in_call
        try:
            pa.in_call = lambda: True
            r = pa.termux_up()
        finally:
            pa.in_call = orig
        self.assertFalse(r["ok"])
        self.assertTrue(r.get("in_call"))

    def test_narration_delivery_postponed_during_call(self):
        import phone_access as pa
        import wa_transport as wt
        orig = pa.in_call
        try:
            pa.in_call = lambda: True
            ok, why = wt.deliver("לא-קיים.ogg", "t-call")
        finally:
            pa.in_call = orig
        self.assertFalse(ok)
        self.assertIn("שיחה", why)

    def test_relock_script_guards_present(self):
        src = open(os.path.join(ROOT, "tools", "phone", "relock.sh"), encoding="utf-8").read()
        self.assertIn("mCallState=[12]", src)
        self.assertIn("lastUserActivityTime=", src)
        self.assertIn("input keyevent 223", src)


if __name__ == "__main__":
    unittest.main()
