from trekk.notify import Notifier, normalize_email, normalize_phone, pretty_phone
from trekk.config import Settings


def test_phone_numbers():
    assert normalize_phone("(602) 555-0143") == "+16025550143"
    assert normalize_phone("602.555.0143") == "+16025550143"
    assert normalize_phone("1 602 555 0143") == "+16025550143"
    assert normalize_phone("+1 602 555 0143") == "+16025550143"
    assert normalize_phone("+44 20 7946 0958") == "+442079460958"
    for bad in ("", "123", "555-0143", "(102) 555-0143", "(602) 155-0143", "+1 602 555 014", "abc"):
        assert normalize_phone(bad) is None, bad
    assert pretty_phone("+16025550143") == "(602) 555-0143"


def test_emails():
    assert normalize_email(" Hiker@Example.COM ") == "Hiker@example.com"
    for bad in ("", "a@b", "a b@c.com", "@c.com", "a@-c.com", "a@c..com"):
        assert normalize_email(bad) is None, bad


def test_console_fallback(tmp_path):
    n = Notifier(Settings(state_dir=tmp_path))
    assert not n.sms_ready and not n.email_ready
    ok, errs = n.send(dict(sms_on=1, phone="+16025550143", email_on=1, email="a@b.co"), "s", "sms", "email")
    assert ok == ["sms", "email"] and errs == []
