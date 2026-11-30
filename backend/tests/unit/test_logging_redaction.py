import json
import logging

from app.core.logging import JsonFormatter, RedactingFilter, log_event, redact


def test_redacts_email_phone_and_secrets():
    text = (
        "send to ahmed.salah@example.com phone +20 100 123 4567 "
        "key=sk-ant-abcdefgh12345678 Authorization: Bearer abc.def.ghijklmnop"
    )
    out = redact(text)
    assert "ahmed.salah@" not in out and "a***@example.com" in out
    assert "100 123 4567" not in out and "***67" in out
    assert "sk-ant-abcdefgh12345678" not in out
    assert "abc.def.ghijklmnop" not in out


def test_redacts_telegram_bot_token():
    assert "AAH" not in redact("token 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw_x")


def test_structured_fields_are_redacted(caplog):
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "email_sent", None, None)
    record.extra_fields = {"recipient": "mona@example.org", "nested": ["01012345678"]}
    RedactingFilter().filter(record)
    payload = json.loads(JsonFormatter().format(record))
    assert payload["recipient"] == "m***@example.org"
    assert payload["nested"] == ["***78"]


def test_arabic_text_untouched():
    assert redact("طلبي رقم 4521 اتأخر") == "طلبي رقم 4521 اتأخر"


def test_log_event_does_not_raise():
    log_event(logging.getLogger("x"), "hello", user="a@b.co")


def test_redacts_provider_organisation_ids():
    detail = "Rate limit reached for model `m` in organization `org_0000example0000aaaa`"
    assert "org_0000example" not in redact(detail) and "org_***" in redact(detail)
