"""29.11.2026: הודעה שהיא בעצם מספר רישוי (+ מילת בקשה) מריצה gov_vehicle בקוד; טלפון לא; ושינוי ספרה אחת נבדק בכלי."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import prefetch
import gov_israel


def test_plate_message_runs_vehicle_tool():
    assert prefetch.plan("43811501 תן לי פרטים") == [("gov_vehicle", {"plate": "43811501"})]
    assert prefetch.plan("לוחית 4381150") == [("gov_vehicle", {"plate": "4381150"})]


def test_phone_and_chatter_are_not_plates():
    assert prefetch.plan("0504747467") == []
    assert prefetch.plan("שלום 43811501 מה קורה אצלך היום") == []


def test_plate_variants_are_one_digit_off():
    v = gov_israel._plate_variants("4381150")
    assert "43811501" in v and "438150" not in v and "4381150" not in v
    assert all(len(x) in (7, 8) for x in v)
