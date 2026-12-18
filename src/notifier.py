"""Optional Telegram notifications for high-scoring leads."""

from __future__ import annotations

import logging
from typing import Any

import requests

from .config import get_env
from .db import is_hot_lead

logger = logging.getLogger(__name__)


def notify_telegram(leads: list[dict[str, Any]], min_score: int = 7) -> int:
    """Send hot leads (score >= min_score + persona hot-lead criteria) to Telegram."""
    token = get_env("TELEGRAM_BOT_TOKEN")
    chat_id = get_env("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        logger.info("Telegram not configured; skipping notifications.")
        return 0

    high_leads = [
        l for l in leads if int(l.get("score") or 0) >= min_score and is_hot_lead(l)
    ]
    if not high_leads:
        return 0

    sent = 0
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for lead in high_leads:
        text = (
            f"New Lead ({lead.get('score')}/10) | {lead.get('platform')}\n"
            f"Who: {lead.get('name_handle')} ({lead.get('niche')})\n"
            f"Offer: {lead.get('offer_type')}\n"
            f"Why: {lead.get('reason')}\n"
            f"Link: {lead.get('link')}\n\n"
            f"Opener:\n{lead.get('suggested_opening_line')}"
        )
        try:
            resp = requests.post(
                url,
                json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
                timeout=15,
            )
            if resp.ok:
                sent += 1
            else:
                logger.warning("Telegram API error (%s): %s", resp.status_code, resp.text[:200])
        except requests.RequestException as exc:
            logger.warning("Telegram request failed: %s", exc)

    return sent
