"""בדיקות לבולד על מילים חשובות (כללים בקוד: מועד, סכום, שעה). בלי מודל ובלי רשת."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nikud_client as n  # noqa: E402


class BoldRules(unittest.TestCase):
    def test_deadline(self):
        self.assertIn("*עד יום חמישי*", n.emphasize("אני מגיע מחר בשמונה בבוקר לפגישה עם הקבלן, ויש לשלם עד יום חמישי"))

    def test_amount(self):
        self.assertIn("*1,250 ₪*", n.emphasize("התשלום הוא 1,250 ₪ והפגישה במשרד שלנו"))

    def test_time(self):
        self.assertIn("*בשעה 14:30*", n.emphasize("נא להגיע לפגישה במשרד בשעה 14:30 ולהביא מסמכים"))

    def test_already_bold_untouched(self):
        s = "ההודעה כבר *מודגשת* ויש בה גם עד יום חמישי"
        self.assertEqual(n.emphasize(s), s)

    def test_short_untouched(self):
        self.assertEqual(n.emphasize("בסדר גמור"), "בסדר גמור")

    def test_link_not_wrapped(self):
        s = "הנה הקישור https://example.com/עד-יום-חמישי ויש לשלם 100 שקל בהקדם"
        self.assertNotIn("*עד-יום", n.emphasize(s))


if __name__ == "__main__":
    unittest.main()
