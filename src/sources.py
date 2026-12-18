"""Data source wrappers using Agent Reach CLI (read-only) with caching and graceful fallback."""

from __future__ import annotations

import json
import logging
import random
import subprocess
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class PostCache:
    """Persistent JSON cache of seen post URLs so the same post is never processed twice."""

    def __init__(self, cache_path: str | Path) -> None:
        self.path = Path(cache_path)
        self.seen: set[str] = set()
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self.seen = {str(x) for x in data}
            except Exception as exc:
                logger.warning("Could not read cache %s: %s", self.path, exc)

    def contains(self, url: str) -> bool:
        return url.strip() in self.seen

    def add_many(self, urls: list[str]) -> None:
        for u in urls:
            if u:
                self.seen.add(u.strip())

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Keep cache bounded to most recent 10,000 entries
        items = sorted(self.seen)[-10000:]
        self.path.write_text(json.dumps(items, indent=2), encoding="utf-8")


def _run_agent_reach(args: list[str], timeout_sec: int = 60) -> dict[str, Any]:
    """Run `agent-reach` and parse its JSON response safely."""
    cmd = ["agent-reach", *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
    except FileNotFoundError:
        return {
            "ok": False,
            "error": {
                "code": "NOT_INSTALLED",
                "message": "agent-reach CLI not found on PATH.",
            },
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": {"code": "TIMEOUT", "message": f"Timed out after {timeout_sec}s"},
        }

    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        return {
            "ok": False,
            "error": {
                "code": "EMPTY_OUTPUT",
                "message": (proc.stderr or "Empty output from agent-reach").strip(),
            },
        }

    # Agent Reach usually emits one compact JSON line, but warnings can precede it
    # and some payloads are pretty-printed. Parse the whole output first, then any
    # embedded JSON object, so one malformed wrapper never drops a whole channel.
    decoder = json.JSONDecoder()
    for start in [0] + [i for i, ch in enumerate(raw_out) if ch == "{"]:
        try:
            obj, _ = decoder.raw_decode(raw_out[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj

    return {
        "ok": False,
        "error": {"code": "PARSE_ERROR", "message": raw_out[:300]},
    }


def _normalize_item(item: dict[str, Any], platform: str, query: str) -> dict[str, Any]:
    """Normalize an Agent Reach item into our internal candidate dict."""
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    followers = (
        raw.get("followers_count")
        or raw.get("subscriber_count")
        or raw.get("channel_follower_count")
        or raw.get("author_followers")
    )
    if followers is not None:
        try:
            followers = int(followers)
        except (TypeError, ValueError):
            followers = None

    return {
        "platform": platform,
        "name_handle": str(item.get("author") or raw.get("channel") or "Unknown").strip(),
        "link": str(item.get("url") or "").strip(),
        "title": str(item.get("title") or "").strip(),
        "text": str(item.get("text") or "").strip(),
        "published_at": str(item.get("published_at") or "").strip(),
        "followers_subscribers": followers,
        "source_query": query,
        "raw": raw,
    }


def _sleep_random(min_s: float, max_s: float) -> None:
    delay = random.uniform(min_s, max(min_s, max_s))
    logger.debug("Sleeping %.1fs before next search...", delay)
    time.sleep(delay)


def search_x(
    queries: list[str],
    limit: int,
    min_delay: float,
    max_delay: float,
    cache: PostCache,
) -> tuple[list[dict[str, Any]], str | None]:
    """Search X (Twitter) via Agent Reach. Degrades gracefully on login/block/rate errors."""
    results: list[dict[str, Any]] = []
    for idx, query in enumerate(queries):
        if idx > 0:
            _sleep_random(min_delay, max_delay)

        logger.info("[X] Searching: %s", query)
        resp = _run_agent_reach(
            ["twitter", "search", query, "--limit", str(limit)],
            timeout_sec=75,
        )
        if not resp.get("ok"):
            err = resp.get("error") or {}
            code = err.get("code", "UNKNOWN")
            msg = err.get("message", "Unknown error")
            logger.warning("[X] Failed (%s): %s — skipping remaining X queries.", code, msg)
            return results, f"X skipped ({code}): {msg}"

        for item in resp.get("items") or []:
            cand = _normalize_item(item, platform="X", query=query)
            if cand["link"] and not cache.contains(cand["link"]):
                results.append(cand)

    return results, None


def search_youtube(
    queries: list[str],
    limit: int,
    min_delay: float,
    max_delay: float,
    cache: PostCache,
) -> tuple[list[dict[str, Any]], str | None]:
    """Search YouTube via Agent Reach (yt-dlp backend)."""
    results: list[dict[str, Any]] = []
    for idx, query in enumerate(queries):
        if idx > 0:
            _sleep_random(min_delay, max_delay)

        logger.info("[YouTube] Searching: %s", query)
        resp = _run_agent_reach(
            ["youtube", "search", query, "--limit", str(limit)],
            timeout_sec=75,
        )
        if not resp.get("ok"):
            err = resp.get("error") or {}
            code = err.get("code", "UNKNOWN")
            msg = err.get("message", "Unknown error")
            logger.warning("[YouTube] Query '%s' failed (%s): %s", query, code, msg)
            if code in ("NOT_INSTALLED", "NEED_SETUP", "RATE_LIMITED"):
                return results, f"YouTube stopped ({code}): {msg}"
            continue

        for item in resp.get("items") or []:
            cand = _normalize_item(item, platform="YouTube", query=query)
            if cand["link"] and not cache.contains(cand["link"]):
                results.append(cand)

    return results, None
