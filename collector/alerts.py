"""Email an alert when mains voltage leaves the normal band.

Settings live in the same file as the Tapo credentials
(~/.config/tapo-voltage/credentials.env) and are never printed:

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=you@gmail.com
    SMTP_PASSWORD=<16-character Google App Password, not your login password>
    ALERT_TO=where-to-send@example.com

    # Optional. Defaults mirror docs/config.js so the page and the alerts agree.
    ALERT_LOW_VOLTAGE=216
    ALERT_HIGH_VOLTAGE=253
    ALERT_CONSECUTIVE=2

If any of SMTP_HOST / SMTP_USER / SMTP_PASSWORD / ALERT_TO is missing, alerting is
simply off and the collector behaves exactly as it did before.

Policy: one email when the voltage leaves the band for ALERT_CONSECUTIVE readings in
a row, then silence until it comes back, which sends one 'recovered' email. Requiring
consecutive readings keeps a single glitched sample from mailing you.
"""
from __future__ import annotations

import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

DEFAULT_LOW = 216.0
DEFAULT_HIGH = 253.0
DEFAULT_CONSECUTIVE = 2
REQUIRED_KEYS = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")


def normalise_recipients(raw: str) -> str:
    """Accept several addresses separated by commas and/or semicolons.

    smtplib derives recipients from the To header, and it understands commas but
    NOT semicolons: "a@x, b@y" sends to both, while "a@x; b@y" silently sends to
    a@x only. Mail clients train people to type semicolons, so normalise them
    rather than quietly dropping everyone after the first.
    """
    parts = (part.strip() for part in raw.replace(";", ",").split(","))
    return ", ".join(part for part in parts if part)


class VoltageAlerter:
    """Decides when to alert (pure logic) and sends the mail (I/O)."""

    def __init__(self, settings: dict):
        self.to = normalise_recipients(settings.get("ALERT_TO", ""))
        self.enabled = all(settings.get(key) for key in REQUIRED_KEYS) and bool(self.to)
        self.host = settings.get("SMTP_HOST", "")
        self.port = int(settings.get("SMTP_PORT") or 587)
        self.user = settings.get("SMTP_USER", "")
        self._password = settings.get("SMTP_PASSWORD", "")
        self.low = float(settings.get("ALERT_LOW_VOLTAGE") or DEFAULT_LOW)
        self.high = float(settings.get("ALERT_HIGH_VOLTAGE") or DEFAULT_HIGH)
        self.consecutive = max(1, int(settings.get("ALERT_CONSECUTIVE") or DEFAULT_CONSECUTIVE))
        self._streak = 0
        self._alerted = False

    def describe(self) -> str:
        """A one-line summary for the log. Never includes the password."""
        if not self.enabled:
            return "Voltage alerts off (no SMTP settings in the credentials file)"
        return (
            f"Voltage alerts on: outside {self.low:g}-{self.high:g} V "
            f"for {self.consecutive} readings in a row -> {self.to}"
        )

    def check(self, voltage: float | None) -> tuple[str, str] | None:
        """Return (subject, body) if an email is due, else None. No I/O."""
        if not self.enabled or voltage is None:
            return None
        when = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
        band = f"{self.low:g}-{self.high:g} V"

        if voltage < self.low or voltage > self.high:
            self._streak += 1
            if self._streak >= self.consecutive and not self._alerted:
                self._alerted = True
                side = "below" if voltage < self.low else "above"
                return (
                    f"Voltage alert: {voltage:g} V",
                    f"Mains voltage is {voltage:g} V, {side} the normal {band} band.\n"
                    f"Seen on {self._streak} consecutive readings.\n"
                    f"Time: {when}\n",
                )
            return None

        self._streak = 0
        if self._alerted:
            self._alerted = False
            return (
                f"Voltage back to normal: {voltage:g} V",
                f"Mains voltage has returned to {voltage:g} V, inside the {band} band.\n"
                f"Time: {when}\n",
            )
        return None

    def send(self, subject: str, body: str) -> None:
        """Send one mail over STARTTLS. Raises on failure; the caller logs it."""
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.user
        message["To"] = self.to
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(self.user, self._password)
            smtp.send_message(message)
