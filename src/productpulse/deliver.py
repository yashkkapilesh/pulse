"""Delivery: files (default), Slack incoming webhook, SMTP email.

Secrets come only from environment variables and are never logged.

Slack:  PULSE_SLACK_WEBHOOK=https://hooks.slack.com/services/...
Email:  PULSE_SMTP_HOST, PULSE_SMTP_PORT (587), PULSE_SMTP_USER, PULSE_SMTP_PASSWORD,
        PULSE_EMAIL_FROM, PULSE_EMAIL_TO (comma-separated), PULSE_SMTP_SSL=1 for implicit TLS (465)
"""

from __future__ import annotations

import json
import smtplib
import ssl
import urllib.parse
import urllib.request
from collections.abc import Mapping
from email.message import EmailMessage
from pathlib import Path

from productpulse.models import Digest
from productpulse.net import USER_AGENT, require_https
from productpulse.render import headline, period, safe_url, source_name
from productpulse.text import truncate

SLACK_HOSTS = {"hooks.slack.com", "hooks.slack-gov.com"}


class DeliveryError(Exception):
    pass


def write_files(outputs: Mapping[str, str], out_dir: Path, stem: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = {"md": "md", "html": "html", "json": "json", "svg": "svg"}
    written = []
    for fmt, content in outputs.items():
        path = out_dir / f"{stem}.{ext[fmt]}"
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def _slack_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_payload(d: Digest, top: int = 5) -> dict:
    lines = [f"*{_slack_escape(d.product)} pulse* ({period(d)})", f"*{_slack_escape(headline(d))}*", "", _slack_escape(d.summary), ""]
    for n, it in enumerate(d.mentions[:top], 1):
        title = _slack_escape(truncate(it.title, 100)).replace("|", "∣")
        url = safe_url(it.url)
        label = f"<{url}|{title}>" if url else title
        lines.append(f"{n}. {label} ({source_name(it.source)}, {it.sentiment})")
    if d.competitor_moves:
        lines.append("")
        lines.append("*Competitor moves*")
        for it in d.competitor_moves[:3]:
            url = safe_url(it.url)
            title = _slack_escape(truncate(it.title, 100)).replace("|", "∣")
            lines.append(f"• <{url}|{title}>" if url else f"• {title}")
    return {"text": "\n".join(lines)}


def send_slack(d: Digest, env: Mapping[str, str], timeout: float = 15.0) -> None:
    hook = env.get("PULSE_SLACK_WEBHOOK", "").strip()
    if not hook:
        raise DeliveryError("PULSE_SLACK_WEBHOOK is not set")
    require_https(hook)
    if urllib.parse.urlsplit(hook).hostname not in SLACK_HOSTS:
        raise DeliveryError("PULSE_SLACK_WEBHOOK must be a hooks.slack.com URL")
    data = json.dumps(slack_payload(d)).encode()
    req = urllib.request.Request(hook, data=data, method="POST", headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(1024)
    except Exception as e:  # never echo the webhook URL
        raise DeliveryError(f"Slack delivery failed: {type(e).__name__}") from None


def build_email(d: Digest, markdown: str, html: str, env: Mapping[str, str]) -> EmailMessage:
    sender = env.get("PULSE_EMAIL_FROM", "").strip()
    to = [t.strip() for t in env.get("PULSE_EMAIL_TO", "").split(",") if t.strip()]
    if not sender or not to:
        raise DeliveryError("PULSE_EMAIL_FROM and PULSE_EMAIL_TO must be set")
    for addr in [sender, *to]:
        if "\n" in addr or "\r" in addr:
            raise DeliveryError("invalid email address")
    msg = EmailMessage()
    msg["Subject"] = f"{d.product} pulse: {headline(d)}".replace("\n", " ")
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    msg.set_content(markdown)
    msg.add_alternative(html, subtype="html")
    return msg


def send_email(d: Digest, markdown: str, html: str, env: Mapping[str, str], timeout: float = 20.0) -> None:
    host = env.get("PULSE_SMTP_HOST", "").strip()
    if not host:
        raise DeliveryError("PULSE_SMTP_HOST is not set")
    msg = build_email(d, markdown, html, env)
    use_ssl = env.get("PULSE_SMTP_SSL", "").strip() in {"1", "true", "yes"}
    port = int(env.get("PULSE_SMTP_PORT", "465" if use_ssl else "587"))
    ctx = ssl.create_default_context()
    user, password = env.get("PULSE_SMTP_USER", ""), env.get("PULSE_SMTP_PASSWORD", "")
    try:
        if use_ssl:
            server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ctx)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
            server.starttls(context=ctx)  # refuse to send credentials in clear text
        with server:
            if user:
                server.login(user, password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise DeliveryError(f"email delivery failed: {type(e).__name__}") from None
