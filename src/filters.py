"""Filtering and deduplication for raw X and YouTube candidates."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

SPAM_PATTERNS = (
    r"\bairdrop\b",
    r"\bcrypto\s+giveaway\b",
    r"\bfollow\s+back\b",
    r"\btelegram\s+vip\b",
    r"\b100x\s+gem\b",
    r"\bwhatsapp\s+me\b",
)


def _parse_date(value: str) -> dt.datetime | None:
    if not value:
        return None
    raw = value.strip()
    # Handle YYYYMMDD from yt-dlp
    if re.fullmatch(r"\d{8}", raw):
        try:
            return dt.datetime.strptime(raw, "%Y%m%d").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            return None
    try:
        parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError:
        return None


def _is_spam(text: str) -> bool:
    if text.count("#") > 6:
        return True
    lower = text.lower()
    return any(re.search(pat, lower) for pat in SPAM_PATTERNS)


def filter_candidates(
    candidates: list[dict[str, Any]],
    *,
    lookback_days: int,
    negative_terms: list[str],
    negative_budget_terms: list[str] | None = None,
    persona_cfg: dict[str, Any] | None = None,
    exclude_retweets: bool,
    exclude_replies: bool,
    seen_links: set[str],
    seen_authors: set[str],
) -> list[dict[str, Any]]:
    """Filter out retweets, replies, self-promo editors, low-budget/too-small/too-big, spam, old posts, and duplicates."""
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=lookback_days)
    neg_lower = [t.strip().lower() for t in (negative_terms + (negative_budget_terms or [])) if t.strip()]
    pcfg = persona_cfg or {}
    x_min = int(pcfg.get("x_too_small_below", 1000))
    x_max = int(pcfg.get("x_too_big_above", 500000))
    yt_min = int(pcfg.get("yt_too_small_below", 1000))
    yt_max = int(pcfg.get("yt_too_big_above", 500000))

    batch_links: set[str] = set()
    batch_authors: set[str] = set()
    kept: list[dict[str, Any]] = []

    for c in candidates:
        link = (c.get("link") or "").strip()
        if not link or link in seen_links or link in batch_links:
            continue

        platform = (c.get("platform") or "").strip()
        handle = (c.get("name_handle") or "").strip()
        author_key = f"{platform.lower()}::{handle.lower()}"
        if handle and (author_key in seen_authors or author_key in batch_authors):
            continue

        # Hard size bounds when follower/subscriber count is available
        f_count = c.get("followers_subscribers")
        if f_count is not None:
            try:
                f_num = int(f_count)
                if platform == "X" and (f_num < x_min or f_num > x_max):
                    continue
                if platform == "YouTube" and (f_num < yt_min or f_num > yt_max):
                    continue
            except (TypeError, ValueError):
                pass

        combined = f"{c.get('title', '')} {c.get('text', '')}".strip()
        lower_text = combined.lower()
        raw = c.get("raw") or {}

        # Platform-specific X noise checks
        if platform == "X":
            if exclude_retweets and (
                combined.startswith("RT @") or bool(raw.get("is_retweet"))
            ):
                continue
            if exclude_replies and (
                combined.lstrip().startswith("@") or bool(raw.get("in_reply_to"))
            ):
                continue

        # Age cutoff (only drop if we have a valid timestamp older than lookback_days)
        pub_dt = _parse_date(c.get("published_at") or "")
        if pub_dt is not None and pub_dt < cutoff:
            continue

        # Negative terms (other editors advertising themselves)
        if any(term in lower_text for term in neg_lower):
            continue

        if _is_spam(combined):
            continue

        batch_links.add(link)
        if handle:
            batch_authors.add(author_key)
        kept.append(c)

    return kept
