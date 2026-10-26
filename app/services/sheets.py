"""Sends each Marist conversation to Maria's Google Sheet (one row per conversation).

The sheet side is a small Google Apps Script web app (see google-sheet/Code.gs).
Set SHEET_WEBHOOK_URL and SHEET_WEBHOOK_KEY on the server to turn it on.
Logging runs in the background and never slows down or breaks a reply.
"""
import re
import threading

import httpx

from app.core.config import settings

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+|00)?\d[\d\s-]{8,15}\d")


def find_email(texts: list[str]) -> str:
    for t in reversed(texts):
        m = EMAIL_RE.search(t or "")
        if m:
            return m.group(0)
    return ""


def find_phone(texts: list[str]) -> str:
    for t in reversed(texts):
        for m in PHONE_RE.finditer(t or ""):
            digits = re.sub(r"\D", "", m.group(0))
            if 10 <= len(digits) <= 15:
                return m.group(0).strip()
    return ""


def _post(payload: dict) -> None:
    try:
        httpx.post(settings.sheet_webhook_url, json=payload, timeout=15, follow_redirects=False)
    except Exception as exc:  # the sheet is a convenience; never break the chat
        print("Sheet log failed:", type(exc).__name__, exc)


def log_turn(*, conversation: str, channel: str, message: str, reply: str,
             whatsapp: str = "", email: str = "", name: str = "", interest: str = "") -> None:
    if not settings.sheet_webhook_url:
        return
    payload = {
        "key": settings.sheet_webhook_key,
        "conversation": conversation,
        "channel": channel,
        "whatsapp": whatsapp,
        "email": email,
        "name": name,
        "interest": interest,
        "message": (message or "")[:1000],
        "reply": (reply or "")[:1000],
    }
    threading.Thread(target=_post, args=(payload,), daemon=True).start()
