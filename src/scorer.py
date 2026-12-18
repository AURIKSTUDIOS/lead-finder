"""LLM lead scoring with configurable provider (Claude default) and safe JSON parsing."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from .config import get_env

logger = logging.getLogger(__name__)

def _build_system_prompt(persona_cfg: dict[str, Any] | None = None) -> str:
    p = persona_cfg or {}
    x_min = int(p.get("x_min_followers", 3000))
    x_max = int(p.get("x_max_followers", 150000))
    yt_min = int(p.get("yt_min_subscribers", 10000))
    yt_max = int(p.get("yt_max_subscribers", 300000))
    min_budget = int(p.get("min_budget_usd", 400))

    return f"""You qualify leads for a freelance video editor & motion designer who sells:
1. VSLs (video sales letters)
2. SaaS explainer / promo videos
3. Short-form social content (reels / shorts / clips)

IDEAL CLIENT PERSONA:
Target a mid-size buyer with real revenue who decides for themselves, not so big they have an in-house video team or ignore DMs. Budget must plausibly be ${min_budget}+ per project.

Best-fit client types in priority order:
1. "coach" — Coaches, course creators, info-product sellers (need VSLs, ads, shorts; often pay $500-$2,000+).
2. "saas" — Small-to-mid SaaS / startups (5-50 employees or funded early-stage) needing explainer/promo/product videos.
3. "youtuber" — Mid-size YouTubers & podcasters selling something (course, community, sponsorships, product) needing shorts/clips/long-form.
4. "agency" — Small agencies & marketing teams outsourcing video overflow.
5. "other" — Anything else.

Size sweet spot:
- X: {x_min:,} to {x_max:,} followers (under 1,000 = too_small; 500k+ or big brand = too_big).
- YouTube: {yt_min:,} to {yt_max:,} subscribers uploading regularly (under 1,000 = too_small; 500k+ / big media = too_big).
- Company: ~3-100 employees or solo founder with a clear paid product.

Positive signals (raise score): sells a paid product/course/coaching/SaaS with link/checkout; explicit hiring-intent; mentions budget/retainer/ongoing work; runs ads/VSL; replies to comments/posts regularly; founder/owner account; long-form uploads with no shorts channel.
Negative signals (lower score or reject): unpaid, rev share only, exposure, free test project, $20-$50/video, looking for cheap, another editor/agency advertising themselves, bot/inactive, no visible offer.

Return ONLY valid JSON with these exact keys:
{{
  "is_real_lead": boolean,
  "score": integer (1 to 10),
  "persona_fit": "best_fit" | "ok" | "poor",
  "client_type": "coach" | "saas" | "youtuber" | "agency" | "other",
  "size_tier": "too_small" | "sweet_spot" | "too_big",
  "likely_budget_400_plus": boolean,
  "budget_estimate": "low" | "medium" | "high",
  "budget_reason": string (one-line reason for the budget estimate),
  "red_flags": array of short strings (empty [] if none),
  "niche": string,
  "offer_type": "VSL" | "SaaS video" | "social content" | "other",
  "budget_signals": string,
  "reason": string (one concise sentence),
  "suggested_opening_line": string (personalized, natural, non-salesy opener referencing their actual post/content)
}}
Output raw JSON only."""


def _build_user_prompt(candidate: dict[str, Any]) -> str:
    return (
        f"Platform: {candidate.get('platform')}\n"
        f"Author/Channel: {candidate.get('name_handle')}\n"
        f"Followers/Subscribers: {candidate.get('followers_subscribers')}\n"
        f"Source Query: {candidate.get('source_query')}\n"
        f"Published At: {candidate.get('published_at')}\n"
        f"Title: {candidate.get('title')}\n"
        f"Content/Description: {(candidate.get('text') or '')[:1500]}\n"
        f"Link: {candidate.get('link')}\n"
    )


def _safe_parse_json(raw_text: str) -> dict[str, Any] | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return None

    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict):
        return None

    score = data.get("score", 1)
    try:
        score = max(1, min(10, int(score)))
    except (TypeError, ValueError):
        score = 1

    offer = str(data.get("offer_type") or "other").strip()
    if offer not in ("VSL", "SaaS video", "social content", "other"):
        offer = "other"

    persona_fit = str(data.get("persona_fit") or "ok").strip()
    if persona_fit not in ("best_fit", "ok", "poor"):
        persona_fit = "ok"

    client_type = str(data.get("client_type") or "other").strip()
    if client_type not in ("coach", "saas", "youtuber", "agency", "other"):
        client_type = "other"

    size_tier = str(data.get("size_tier") or "sweet_spot").strip()
    if size_tier not in ("too_small", "sweet_spot", "too_big"):
        size_tier = "sweet_spot"

    budget_estimate = str(data.get("budget_estimate") or "medium").strip().lower()
    if budget_estimate not in ("low", "medium", "high"):
        budget_estimate = "medium"

    raw_flags = data.get("red_flags")
    red_flags = [str(f).strip()[:120] for f in raw_flags] if isinstance(raw_flags, list) else []

    return {
        "is_real_lead": bool(data.get("is_real_lead", False)),
        "score": score,
        "persona_fit": persona_fit,
        "client_type": client_type,
        "size_tier": size_tier,
        "likely_budget_400_plus": bool(data.get("likely_budget_400_plus", False)),
        "budget_estimate": budget_estimate,
        "budget_reason": str(data.get("budget_reason") or "").strip()[:250],
        "red_flags": red_flags,
        "niche": str(data.get("niche") or "General").strip()[:80],
        "offer_type": offer,
        "budget_signals": str(data.get("budget_signals") or "None visible").strip()[:200],
        "reason": str(data.get("reason") or "Evaluated by LLM.").strip()[:300],
        "suggested_opening_line": str(data.get("suggested_opening_line") or "").strip()[:500],
    }


def _call_anthropic(system_prompt: str, user_prompt: str, model: str) -> str:
    import anthropic

    api_key = get_env("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set in .env")

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=600,
        temperature=0.2,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
    return "\n".join(parts)


def _call_openai(system_prompt: str, user_prompt: str, model: str) -> str:
    from openai import OpenAI

    api_key = get_env("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in .env")

    base_url = get_env("OPENAI_BASE_URL") or None
    client = OpenAI(api_key=api_key, base_url=base_url)
    resp = client.chat.completions.create(
        model=model,
        temperature=0.2,
        max_tokens=600,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def _call_google(system_prompt: str, user_prompt: str, model: str) -> str:
    import requests

    api_key = get_env("GOOGLE_API_KEY") or get_env("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY (or GEMINI_API_KEY) is not set in .env")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 600,
            "responseMimeType": "application/json",
        },
    }
    resp = None
    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            resp = requests.post(url, json=payload, headers={"x-goog-api-key": api_key}, timeout=90)
        except requests.RequestException as exc:
            wait = min(45.0, 5.0 * (2 ** attempt))
            logger.warning(
                "Google API network error (%s); backing off %.1fs (attempt %d/5)",
                type(exc).__name__, wait, attempt + 1,
            )
            time.sleep(wait)
            last_exc = exc
            continue
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = None
            retry_after = resp.headers.get("Retry-After")
            if retry_after:
                try:
                    wait = min(60.0, float(retry_after))
                except ValueError:
                    wait = None
            if wait is None:
                wait = min(45.0, 5.0 * (2 ** attempt))
            logger.warning(
                "Google API %s; backing off %.1fs (attempt %d/5)",
                resp.status_code, wait, attempt + 1,
            )
            time.sleep(wait)
            last_exc = requests.HTTPError(
                f"{resp.status_code} rate limited", response=resp
            )
            continue
        resp.raise_for_status()
        break
    else:
        raise last_exc or RuntimeError("Google API failed after retries")

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "\n".join(p.get("text", "") for p in parts if "text" in p)


def score_candidate(
    candidate: dict[str, Any],
    persona_cfg: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Score a single candidate using the configured LLM provider."""
    provider = get_env("LLM_PROVIDER", "anthropic").lower()
    if provider in ("google", "gemini"):
        default_model = "gemini-3.5-flash-lite"
    elif provider == "openai":
        default_model = "gpt-4o-mini"
    else:
        default_model = "claude-sonnet-4-20250514"

    model = get_env("LLM_MODEL") or default_model
    system_prompt = _build_system_prompt(persona_cfg)
    user_prompt = _build_user_prompt(candidate)

    try:
        if provider == "anthropic":
            raw = _call_anthropic(system_prompt, user_prompt, model)
        elif provider == "openai":
            raw = _call_openai(system_prompt, user_prompt, model)
        elif provider in ("google", "gemini"):
            raw = _call_google(system_prompt, user_prompt, model)
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")
    except Exception as exc:
        logger.error("LLM scoring error (%s): %s", provider, exc)
        return None

    parsed = _safe_parse_json(raw)
    if parsed is None:
        logger.warning("Failed to parse LLM JSON for %s", candidate.get("link"))
    return parsed
