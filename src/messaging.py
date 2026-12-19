"""O.P.A.G.E. message builder, guarantee options, guardrails, and X warm-up helpers.

Outreach is always manual: these helpers only assemble/copy text. They never send.
"""

from __future__ import annotations

import datetime as dt
import re
import time
from typing import Any

from .config import get_env

GUARANTEE_TYPES = (
    "pay_after_approval",
    "delivery_time",
    "revision_cap",
    "fit_guarantee",
)

GUARANTEE_LABELS = {
    "pay_after_approval": "Pay after approval",
    "delivery_time": "Delivery time (N days, or X% off)",
    "revision_cap": "Revision cap (N rounds)",
    "fit_guarantee": "Fit guarantee (redo free or refund deposit)",
}

GUARANTEE_NOTE = (
    "For long VSL jobs, take a 30-50% deposit and use the fit guarantee "
    "instead of pay-after-approval."
)

OUTCOME_WARNING = (
    "This guarantees an outcome you can't control. Use a delivery, approval, "
    "revision or fit guarantee instead."
)

# One default phrasing per offer. Editable in the Message settings panel.
DEFAULT_OFFER_PROBLEMS = {
    "VSL": "the opening seconds could hook harder so more viewers stay to the offer",
    "SaaS video": "the product story could land faster so visitors grasp the value before they scroll",
    "social content": "your long-form uploads could turn into 2-3 shorts a week without re-recording",
    "other": "the pacing could be tighter so the point lands sooner",
}

# Asset phrasing is a NOUN PHRASE (never a verb) because the template supplies the verb.
DEFAULT_OFFER_ASSETS = {
    "VSL": "a sharper 30-second opening cut of your current VSL",
    "SaaS video": "a clean 20-second product-UI teaser clip from your demo",
    "social content": "one punchy vertical short cut from your latest long-form video",
    "other": "a quick 30-second sample edit of your video",
}

DEFAULT_FOLLOWUP_VALUE = "a second 15-second hook variant cut from the same section"

# Exactly one template per platform. X never includes a link.
DEFAULT_TEMPLATES = {
    "X": (
        "Hi {name}, {observation}. {problem}. {sample_sentence}. "
        "If you want a full edit after, {guarantee}. Okay if I send it over? "
        "Totally fine if it's not a fit."
    ),
    "YouTube": (
        "Hi {name}, {observation}. {problem}. {sample_sentence}. "
        "If you want a full edit after, {guarantee}. Okay if I send it over? "
        "Totally fine if it's not a fit."
    ),
    "followup": (
        "Hey {name}, one more thought: I also have {new_value}. "
        "Happy to send both if useful, or I'll leave you be."
    ),
}

OBSERVATION_PLACEHOLDER = (
    'the part of "[video title]" at [timestamp] where you explain '
    '[specific point] was the clearest bit'
)
PROBLEM_PLACEHOLDER = "the opening takes a while to reach that promise"
ASSET_PLACEHOLDER = 'a sharper 30-second opening cut of "[video title]"'
FOLLOWUP_PLACEHOLDER = "a second hook variant cut from the same section"

WATCH_LABEL = (
    "Watch or read this first, then write ONE specific thing you noticed "
    "(add a timestamp if you can)."
)
LENGTH_HINT = "Aim for 50-70 words"

BANNED_OBSERVATION_TERMS = (
    "high-value",
    "high value",
    "budget",
    "revenue",
    "massive",
    "constant need",
    "lead",
)
NOUN_PHRASE_VERBS = ("put", "make", "made", "create", "cut", "edit", "build", "record", "write", "design")
NOUN_PHRASE_HINT = "Write the asset as a noun phrase, e.g. 'a sharper 30-second opening cut of [video title]'."
FOLLOWUP_NOUN_HINT = "Write the follow-up value as a noun phrase, e.g. 'a second hook variant from the same section'."


OUTCOME_PATTERNS = (
    r"\bguarantee\w*\b.*\b(views?|sales?|conversions?|subs?|subscribers?|revenue|roi|leads?|clients?|followers?)\b",
    r"\bguarantee\w*\s+(results?|outcomes?)\b",
    r"\b(100k|10k|50k|1m|million)\s*(views?|subs?|followers?|revenue|sales?)\b",
    r"\bdouble\s+your\s+(sales|views|revenue|conversions)\b",
    r"\bwill\s+get\s+you\s+\d+\s*(views?|sales?|clients?|subs?)\b",
    r"\b(views?|sales?|conversions?|subscribers?|revenue)\s+(guaranteed|is guaranteed)\b",
    r"\b(guaranteed|guarantee)\s+\d+\s*(k|m)?\s*(views?|sales?|followers?|subs?)\b",
)

URL_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|\b[a-z0-9-]+\.(com|io|co|net|org|ng|app|tv)/\S*)",
    re.IGNORECASE,
)
PRICE_PATTERN = re.compile(
    r"(\$\s*\d+|\b\d+\s*(usd|dollars|bucks)\b|"
    r"\b(my rate|rates? (start|is)|pricing (starts|is)|retainer is|per video|per edit)\b)",
    re.IGNORECASE,
)

# Distinct-offer detection for the "one offer per message" warning.
OFFER_KEYWORDS = {
    "VSL": ("vsl", "video sales letter", "sales letter"),
    "SaaS video": ("saas", "product ui", "explainer", "product demo", "product teaser"),
    "social content": ("shorts", "reels", "clips", "tiktok", "vertical short", "social content"),
}


def format_guarantee(
    guarantee_type: str,
    days: int = 5,
    discount_pct: int = 20,
    revisions: int = 3,
    custom_text: str = "",
) -> str:
    """Return the single exact guarantee clause for the selected option.

    A custom line is only used when it does not promise an uncontrollable outcome.
    """
    custom = (custom_text or "").strip().rstrip(".")
    if custom and not has_outcome_guarantee(custom):
        return custom
    if guarantee_type == "delivery_time":
        return f"it's delivered in {int(days)} days or you get {int(discount_pct)}% off"
    if guarantee_type == "revision_cap":
        return f"you get up to {int(revisions)} rounds of revisions until it's right"
    if guarantee_type == "fit_guarantee":
        return "if the first draft misses the brief, I'll redo it free or refund the deposit"
    return "you only pay if you love the first cut"


def first_name(name_handle: str) -> str:
    """Extract a clean short name/handle for greeting."""
    raw = (name_handle or "there").strip()
    raw = re.sub(r"\[SAMPLE\]", "", raw, flags=re.IGNORECASE).strip()
    raw = raw.lstrip("@")
    if not raw:
        return "there"
    parts = re.split(r"[\s_.-]+", raw)
    return parts[0][:24] if parts and parts[0] else raw[:24]


def _clean_fragment(text: str) -> str:
    """Strip user-typed trailing full stops so the template can add exactly one."""
    return (text or "").strip().rstrip(" .")


def _sentence_fragment(text: str) -> str:
    """Capitalise the first letter of a standalone sentence, without changing facts."""
    frag = _clean_fragment(text)
    if not frag:
        return ""
    return re.sub(r"[a-z]", lambda m: m.group(0).upper(), frag, count=1)


def _normalize_message(text: str) -> str:
    """Collapse double spaces and duplicated punctuation."""
    text = re.sub(r"\s+", " ", (text or "")).strip()
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r",\s*\.", ".", text)
    return text.strip()


def build_opage_message(
    *,
    platform: str,
    name_handle: str,
    observation: str,
    problem: str,
    asset: str,
    guarantee_type: str = "pay_after_approval",
    guarantee_days: int = 5,
    guarantee_discount_pct: int = 20,
    guarantee_revisions: int = 3,
    custom_guarantee: str = "",
    sample_already_made: bool = False,
    templates: dict[str, str] | None = None,
) -> str:
    """Assemble an O.P.A.G.E. first message using the platform template.

    Only one guarantee line is ever included. Observation/problem/asset text must
    come from the user; this function invents no facts and never adds a link.
    """
    tpls = templates or DEFAULT_TEMPLATES
    key = "X" if (platform or "").strip().lower() in ("x", "twitter") else "YouTube"
    tpl = tpls.get(key) or DEFAULT_TEMPLATES[key]
    guarantee = _clean_fragment(
        format_guarantee(
            guarantee_type,
            days=guarantee_days,
            discount_pct=guarantee_discount_pct,
            revisions=guarantee_revisions,
            custom_text=custom_guarantee,
        )
    )
    asset_phrase = _clean_fragment(asset)
    if asset_phrase:
        sample_verb = "I made " if sample_already_made else "I can put together "
        sample_sentence = f"{sample_verb}{asset_phrase} as a free sample"
    else:
        sample_sentence = ""
    msg = tpl.format(
        name=first_name(name_handle),
        observation=_sentence_fragment(observation),
        problem=_sentence_fragment(problem),
        sample_sentence=sample_sentence,
        guarantee=guarantee,
    )
    return _normalize_message(msg)


def build_followup_message(
    *,
    name_handle: str,
    new_value: str,
    templates: dict[str, str] | None = None,
) -> str:
    """Assemble the single value-add follow-up message."""
    tpl = (templates or DEFAULT_TEMPLATES).get("followup") or DEFAULT_TEMPLATES["followup"]
    return re.sub(
        r"\s+",
        " ",
        tpl.format(name=first_name(name_handle), new_value=_clean_fragment(new_value)),
    ).strip()


# A quoted video title (e.g. "Video A") is counted as one named thing, matching how
# people read a title in a sentence. Everything else is a whitespace-delimited word.
_WORD_TOKEN = re.compile(r'"[^"]+"|\S+')


def count_words(text: str) -> int:
    """Count words in a drafted message (quoted titles count as one token)."""
    return len([t for t in _WORD_TOKEN.findall(text or "") if t.strip()])


def word_count_info(text: str) -> tuple[int, str]:
    """Return (word_count, status): green 50-70, amber 40-49/71-90, red otherwise."""
    words = count_words(text)
    if 50 <= words <= 70:
        return words, "green"
    if (40 <= words <= 49) or (71 <= words <= 90):
        return words, "amber"
    return words, "red"


def longest_field_hint(
    observation: str, problem: str, asset: str, guarantee: str
) -> str | None:
    """Return a plain-language hint when the message is over 70 words."""
    fields = (
        ("Observation", observation),
        ("Problem", problem),
        ("Asset", asset),
        ("Guarantee", guarantee),
    )
    label, text = max(fields, key=lambda pair: count_words(pair[1]))
    n = count_words(text)
    return f"{label} is {n} words, try shortening it" if n else None


def has_outcome_guarantee(text: str) -> bool:
    """Detect guarantees of uncontrollable outcomes (views, sales, revenue, etc.)."""
    lower = (text or "").lower()
    return any(re.search(pat, lower) for pat in OUTCOME_PATTERNS)


def has_url(text: str) -> bool:
    return bool(URL_PATTERN.search(text or ""))


def has_price_or_rate(text: str) -> bool:
    return bool(PRICE_PATTERN.search(text or ""))


def count_offer_mentions(text: str) -> int:
    """Count how many distinct offers are mentioned in a message."""
    lower = (text or "").lower()
    return sum(
        1 for keywords in OFFER_KEYWORDS.values() if any(k in lower for k in keywords)
    )


def message_warnings(text: str, platform: str, custom_guarantee: str = "") -> list[str]:
    """Return all applicable soft warnings for a drafted message."""
    warnings: list[str] = []
    if has_outcome_guarantee(text) or has_outcome_guarantee(custom_guarantee):
        warnings.append(OUTCOME_WARNING)
    if (platform or "").strip().lower() in ("x", "twitter") and has_url(text):
        warnings.append("links in first DMs trigger spam filters — remove the link from X messages.")
    if has_price_or_rate(text):
        warnings.append("This message mentions a price or rate. Keep pricing out of the first message.")
    if count_offer_mentions(text) > 1:
        warnings.append("More than one offer is mentioned. Use one offer per message.")
    return warnings


def suggestions_from_lead(lead: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, str]:
    """Never pre-fill O/P/A from research fields; they start empty by design.

    Only the follow-up value has a reusable default. Research notes are shown
    separately in the UI and are never inserted into an outgoing message.
    """
    cfg = settings or {}
    followups = {"default": DEFAULT_FOLLOWUP_VALUE, **(cfg.get("followup_values") or {})}
    return {
        "observation": "",
        "problem": "",
        "asset": "",
        "followup_new_value": str(followups.get("default") or DEFAULT_FOLLOWUP_VALUE),
    }


def research_notes_from_lead(lead: dict[str, Any]) -> list[tuple[str, str]]:
    """Return private research fields as (label, value) pairs for a collapsed section."""
    notes: list[tuple[str, str]] = []
    for label, field in (
        ("Why", "reason"),
        ("Budget", "budget_reason"),
        ("Budget signals", "budget_signals"),
        ("Red flags", "red_flags"),
        ("Notes", "notes"),
        ("Old opening line", "suggested_opening_line"),
    ):
        value = lead.get(field)
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        value = (str(value or "")).strip()
        if value:
            notes.append((label, value))
    return notes


def validate_observation(observation: str, name_handle: str) -> list[str]:
    """Return plain-language reasons why an observation is not safe to copy."""
    text = (observation or "").strip()
    reasons: list[str] = []
    names = {first_name(name_handle).lower()}
    raw = re.sub(r"\[SAMPLE\]", "", str(name_handle or ""), flags=re.IGNORECASE).lstrip("@").strip().lower()
    if raw:
        names.add(raw)
        names.update(p for p in re.split(r"[\s_.-]+", raw) if len(p) > 2)
    if any(name and re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE) for name in names):
        reasons.append("Remove the lead's name or handle from the observation.")
    matched = [
        term for term in BANNED_OBSERVATION_TERMS
        if re.search(r"\b" + re.escape(term) + r"\b", text, re.IGNORECASE)
    ]
    if matched:
        reasons.append("Remove research words: " + ", ".join(matched) + ".")
    n = count_words(text)
    if not (8 <= n <= 30):
        reasons.append(f"Observation must be 8-30 words (currently {n}).")
    return reasons


def validate_noun_phrase(text: str, hint: str = NOUN_PHRASE_HINT) -> str | None:
    """Flag a verb-first value that belongs in a sentence rather than a noun slot."""
    phrase = (text or "").strip()
    first = re.match(r"[A-Za-z]+", phrase)
    if first and first.group(0).lower() in NOUN_PHRASE_VERBS:
        return hint
    return None


def copy_checklist(
    *,
    observation: str,
    name_handle: str,
    guarantee: str,
    message: str,
    platform: str,
    custom_guarantee: str = "",
) -> list[dict[str, Any]]:
    """Return the five (or six, for X) automatic copy-gate items."""
    items: list[dict[str, Any]] = [
        {
            "label": "Mentions one specific thing from their content",
            "ok": not validate_observation(observation, name_handle),
        },
        {"label": "One guarantee only", "ok": bool(guarantee.strip()) and not has_outcome_guarantee(custom_guarantee)},
        {"label": "70 words or fewer", "ok": count_words(message) <= 70},
    ]
    if (platform or "").strip().lower() in ("x", "twitter"):
        items.append(
            {
                "label": "No links, no prices",
                "ok": not has_url(message) and not has_price_or_rate(message),
            }
        )
    return items


def is_x_warm(lead: dict[str, Any], today: dt.date | None = None) -> tuple[bool, int, int]:
    """Return (is_warm, interactions, days_since_started) for an X lead.

    Warm = 3+ public interactions (replies + liked/replied/quote-posted checklist)
    over at least 7 days.
    """
    today = today or dt.date.today()
    count = int(lead.get("warmup_replies_count") or 0)
    count += sum(
        1
        for flag in ("warmup_liked", "warmup_replied", "warmup_quote_posted")
        if lead.get(flag)
    )
    started_raw = lead.get("warmup_started_at")
    days_elapsed = 0
    if started_raw:
        try:
            started_date = dt.date.fromisoformat(str(started_raw)[:10])
            days_elapsed = max(0, (today - started_date).days)
        except ValueError:
            days_elapsed = 0
    return (count >= 3 and days_elapsed >= 7), count, days_elapsed


def has_llm_key() -> bool:
    """Return True if an LLM API key is already configured in env/secrets."""
    return bool(
        get_env("GOOGLE_API_KEY")
        or get_env("GEMINI_API_KEY")
        or get_env("ANTHROPIC_API_KEY")
        or get_env("OPENAI_API_KEY")
    )


POLISH_SYSTEM_PROMPT = """You polish the wording of a short outreach message.
Return ONLY the rewritten message text, nothing else.
Rules:
- Keep the meaning and all facts identical. Add no new claims, facts, numbers, results,
  testimonials, client counts, prices, links, offers, or guarantees.
- Keep the guarantee sentence EXACTLY as written, word for word.
- Keep the same one offer and roughly the same length (50-70 words).
- Natural, plain, non-salesy tone; no flattery."""


def _polish_call(prompt: str) -> str:
    provider = get_env("LLM_PROVIDER", "anthropic").lower()
    if provider in ("google", "gemini"):
        import requests

        api_key = get_env("GOOGLE_API_KEY") or get_env("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("No Google/Gemini key configured")
        model = get_env("LLM_MODEL") or "gemini-3.5-flash-lite"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        resp = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.post(
                    url,
                    json={
                        "systemInstruction": {"parts": [{"text": POLISH_SYSTEM_PROMPT}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 400},
                    },
                    headers={"x-goog-api-key": api_key},
                    timeout=60,
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(min(20.0, 5.0 * (2**attempt)))
                    continue
                resp.raise_for_status()
                break
            except Exception as exc:  # noqa: BLE001 - surface through caller fallback
                last_exc = exc
                time.sleep(min(20.0, 3.0 * (2**attempt)))
        else:
            raise last_exc or RuntimeError("Polish request failed")
        parts = ((resp.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "\n".join(p.get("text", "") for p in parts if "text" in p).strip()

    if provider == "openai":
        from openai import OpenAI

        api_key = get_env("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("No OpenAI key configured")
        client = OpenAI(api_key=api_key, base_url=get_env("OPENAI_BASE_URL") or None)
        resp = client.chat.completions.create(
            model=get_env("LLM_MODEL") or "gpt-4o-mini",
            temperature=0.3,
            max_tokens=400,
            messages=[
                {"role": "system", "content": POLISH_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return (resp.choices[0].message.content or "").strip()

    import anthropic

    api_key = get_env("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("No Anthropic key configured")
    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=get_env("LLM_MODEL") or "claude-sonnet-4-20250514",
        max_tokens=400,
        temperature=0.3,
        system=POLISH_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    return "\n".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def polish_wording(message: str, guarantee_line: str) -> tuple[str, bool]:
    """Return (polished_message, success). Never changes the guarantee or adds claims."""
    if not message or not has_llm_key():
        return message, False
    prompt = (
        "Polish this message:\n\n" + message + "\n\n"
        "Keep this guarantee sentence verbatim: \"" + guarantee_line + "\""
    )
    try:
        polished = re.sub(r"\s+", " ", _polish_call(prompt)).strip()
    except Exception:
        return message, False
    if not polished or polished == message:
        return message, False
    # Safety: reject any rewrite that drops the guarantee or introduces a claim.
    if guarantee_line not in polished:
        return message, False
    if has_outcome_guarantee(polished) or has_url(polished) or has_price_or_rate(polished):
        return message, False
    if count_offer_mentions(polished) != count_offer_mentions(message):
        return message, False
    return polished, True
