"""Sending alerts: email through Resend's HTTPS API (or any SMTP server), text messages through Twilio's REST API.

Nothing is configured? Messages are printed to the log instead (handy in development), and the
alert is still recorded so the Watching page shows it.
"""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import httpx

log = logging.getLogger("trekk.notify")

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                      r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


def normalize_phone(raw: str) -> str | None:
    """US numbers to E.164 (+15555550123). Numbers that start with + keep their country code.
    Returns None when it can't be a real phone number."""
    raw = (raw or "").strip()
    if not raw:
        return None
    plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if plus:
        if digits.startswith("1"):
            digits = digits[1:]
            if len(digits) != 10:
                return None
        elif 8 <= len(digits) <= 15:
            return "+" + digits
        else:
            return None
    elif len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        return None                      # NANP: area code and exchange can't start with 0 or 1
    return "+1" + digits


def normalize_email(raw: str) -> str | None:
    e = (raw or "").strip()
    if not e or len(e) > 254 or not EMAIL_RE.match(e):
        return None
    local, _, domain = e.rpartition("@")
    return f"{local}@{domain.lower()}"


def pretty_phone(e164: str) -> str:
    if e164 and e164.startswith("+1") and len(e164) == 12:
        d = e164[2:]
        return f"({d[:3]}) {d[3:6]}-{d[6:]}"
    return e164 or ""


class Notifier:
    def __init__(self, settings):
        self.s = settings

    @property
    def sms_ready(self):
        return bool(self.s.twilio_sid and self.s.twilio_token and self.s.twilio_from)

    @property
    def email_ready(self):
        return bool((self.s.resend_api_key or self.s.smtp_host) and self.s.email_from)

    @property
    def email_via(self):
        return "resend" if self.s.resend_api_key else "smtp" if self.s.smtp_host else "console"

    def send_sms(self, to: str, body: str) -> tuple[bool, str]:
        if not self.sms_ready:
            log.warning("SMS (not configured, printed instead) to %s: %s", to, body)
            return True, "console"
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.s.twilio_sid}/Messages.json"
        try:
            r = httpx.post(url, data={"To": to, "From": self.s.twilio_from, "Body": body},
                           auth=(self.s.twilio_sid, self.s.twilio_token), timeout=20)
            if r.status_code in (200, 201):
                return True, r.json().get("sid", "sent")
            return False, f"twilio {r.status_code}: {r.text[:200]}"
        except httpx.HTTPError as e:
            return False, f"twilio error: {e}"

    def send_email(self, to: str, subject: str, text: str, html: str | None = None) -> tuple[bool, str]:
        if not self.email_ready:
            log.warning("EMAIL (not configured, printed instead) to %s: %s\n%s", to, subject, text)
            return True, "console"
        if self.s.resend_api_key:
            return self._send_resend(to, subject, text, html)
        msg = EmailMessage()
        msg["From"] = formataddr(("TREKK", self.s.email_from))
        msg["To"] = to
        msg["Subject"] = subject
        msg["Message-ID"] = make_msgid(domain=self.s.email_from.split("@")[-1])
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
        try:
            if self.s.smtp_port == 465:
                with smtplib.SMTP_SSL(self.s.smtp_host, 465, context=ssl.create_default_context(), timeout=30) as smtp:
                    self._login_send(smtp, msg)
            else:
                with smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=30) as smtp:
                    if self.s.smtp_starttls:
                        smtp.starttls(context=ssl.create_default_context())
                    self._login_send(smtp, msg)
            return True, "sent"
        except (smtplib.SMTPException, OSError) as e:
            return False, f"smtp error: {e}"

    def _send_resend(self, to, subject, text, html=None):
        body = {"from": f"TREKK <{self.s.email_from}>", "to": [to], "subject": subject, "text": text}
        if html:
            body["html"] = html
        try:
            r = httpx.post("https://api.resend.com/emails", json=body, timeout=20,
                           headers={"Authorization": f"Bearer {self.s.resend_api_key}"})
            if r.status_code in (200, 201, 202):
                return True, r.json().get("id", "sent")
            return False, f"resend {r.status_code}: {r.text[:200]}"
        except httpx.HTTPError as e:
            return False, f"resend error: {e}"

    def admin(self, subject: str, text: str) -> bool:
        """A note to whoever runs this site (scraper down, alerts failing). Email only."""
        if not self.s.admin_email:
            log.warning("ADMIN (no TREKK_ADMIN_EMAIL): %s\n%s", subject, text)
            return False
        good, info = self.send_email(self.s.admin_email, f"[TREKK] {subject}", text)
        if not good:
            log.error("admin email failed: %s", info)
        return good

    def _login_send(self, smtp, msg):
        if self.s.smtp_user:
            smtp.login(self.s.smtp_user, self.s.smtp_password)
        smtp.send_message(msg)

    def send(self, watch: dict, subject: str, sms_text: str, email_text: str) -> tuple[list, list]:
        """Sends on every channel the watch has switched on. Returns (channels delivered, errors)."""
        ok, errs = [], []
        if watch.get("sms_on") and watch.get("phone"):
            good, info = self.send_sms(watch["phone"], sms_text)
            (ok if good else errs).append("sms" if good else info)
        if watch.get("email_on") and watch.get("email"):
            good, info = self.send_email(watch["email"], subject, email_text)
            (ok if good else errs).append("email" if good else info)
        return ok, errs
