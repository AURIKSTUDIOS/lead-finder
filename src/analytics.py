"""Goal pacing, backward outreach math, forecasts, milestones, and offer-type analytics."""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

import pandas as pd

from .db import VALID_OFFER_TYPES


def _to_date(val: Any) -> dt.date | None:
    if not val or not isinstance(val, str):
        return None
    try:
        return dt.date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _pace_color(diff_pct: float) -> str:
    """Return green when on/ahead of pace, amber within 25% behind, red >25% behind."""
    if diff_pct >= 0:
        return "green"
    if diff_pct >= -25.0:
        return "amber"
    return "red"


def compute_goal_metrics(
    leads: list[dict[str, Any]],
    goal_cfg: dict[str, Any],
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Compute all Money Goal Tracker metrics from leads and config.yaml."""
    today = today or dt.date.today()
    goal_amount = float(goal_cfg.get("amount", 14000))
    deadline = _to_date(goal_cfg.get("deadline")) or dt.date(2027, 8, 31)
    milestones_targets = [float(m) for m in goal_cfg.get("milestones", [1000, 3000, 5000, 7000, 10000, 14000])]
    behind_warn_pct = float(goal_cfg.get("behind_pace_warning_pct", 15))
    defaults = goal_cfg.get("defaults", {})
    default_reply_rate = float(defaults.get("reply_rate", 0.15))
    default_reply_to_deal_rate = float(
        defaults.get("reply_to_deal_rate", defaults.get("win_rate", 0.25))
    )
    default_avg_deal = float(defaults.get("avg_deal_size", 400.0))

    # Cash received vs pipeline value
    cash_earned = sum(float(l.get("amount_paid") or 0.0) for l in leads)
    remaining = max(0.0, goal_amount - cash_earned)
    pct_complete = min(100.0, (cash_earned / goal_amount * 100.0) if goal_amount > 0 else 0.0)

    open_pipeline_value = sum(
        float(l.get("deal_value") or 0.0)
        for l in leads
        if l.get("status") in ("replied", "negotiating")
    )
    total_deal_value = sum(float(l.get("deal_value") or 0.0) for l in leads)
    outstanding_payments = sum(
        max(0.0, float(l.get("deal_value") or 0.0) - float(l.get("amount_paid") or 0.0))
        for l in leads
        if l.get("status") == "won"
    )

    # Time & pacing
    days_remaining = max(1, (deadline - today).days)
    weeks_remaining = max(1.0, days_remaining / 7.0)
    months_remaining = max(1.0, days_remaining / 30.4375)

    req_weekly = remaining / weeks_remaining
    req_monthly = remaining / months_remaining

    # Determine start date for straight-line pacing
    candidate_dates = [
        d
        for l in leads
        for d in (_to_date(l.get("payment_date")), _to_date(l.get("date_found")))
        if d is not None
    ]
    start_date = min(candidate_dates) if candidate_dates else (today - dt.timedelta(days=30))
    if start_date >= deadline:
        start_date = today - dt.timedelta(days=30)

    total_span_days = max(1, (deadline - start_date).days)
    elapsed_days = max(1, min(total_span_days, (today - start_date).days))
    days_of_data = max(0, (today - min(candidate_dates)).days) if candidate_dates else 0
    expected_by_now = goal_amount * (elapsed_days / total_span_days)
    pace_diff = cash_earned - expected_by_now
    pace_diff_pct = (pace_diff / expected_by_now * 100.0) if expected_by_now > 0 else 0.0
    is_getting_started = days_of_data < 7
    is_behind_warning = (not is_getting_started) and (pace_diff_pct < -behind_warn_pct)

    # Funnel rates (replace defaults once threshold sample sizes exist)
    contacted_leads = [
        l for l in leads if l.get("status") in ("contacted", "replied", "negotiating", "won", "lost")
    ]
    replied_leads = [l for l in leads if l.get("status") in ("replied", "negotiating", "won")]
    won_leads = [l for l in leads if l.get("status") == "won"]

    n_contacted = len(contacted_leads)
    n_replied = len(replied_leads)
    n_won = len(won_leads)

    real_reply_rate = (n_replied / n_contacted) if n_contacted > 0 else 0.0
    real_reply_to_deal_rate = (n_won / n_replied) if n_replied > 0 else 0.0
    real_win_rate = (n_won / n_contacted) if n_contacted > 0 else 0.0
    won_deals = [float(l.get("deal_value") or l.get("amount_paid") or 0.0) for l in won_leads]
    real_avg_deal = (sum(won_deals) / len(won_deals)) if won_deals and sum(won_deals) > 0 else 0.0

    using_real_reply = n_contacted >= 20
    using_real_reply_to_deal = n_replied >= 5
    using_real_avg_deal = real_avg_deal > 0

    reply_rate_source = "using your real data" if using_real_reply else "using defaults"
    reply_to_deal_source = "using your real data" if using_real_reply_to_deal else "using defaults"
    avg_deal_source = "using your real data" if using_real_avg_deal else "using defaults"
    using_default_rates = not (using_real_reply and using_real_reply_to_deal)

    eff_reply_rate = max(0.01, real_reply_rate) if using_real_reply else default_reply_rate
    eff_reply_to_deal_rate = (
        max(0.01, real_reply_to_deal_rate)
        if using_real_reply_to_deal
        else default_reply_to_deal_rate
    )
    eff_conversion_rate = eff_reply_rate * eff_reply_to_deal_rate
    eff_win_rate = eff_conversion_rate
    eff_avg_deal = real_avg_deal if using_real_avg_deal else default_avg_deal

    # Working backwards from funnel:
    # deals_needed = remaining / avg_deal; deals_per_week = deals_needed / weeks_remaining
    # contacts_per_week = deals_per_week / (reply_rate * reply_to_deal_rate)
    deals_needed = (remaining / eff_avg_deal) if eff_avg_deal > 0 else 0.0
    deals_per_week = (deals_needed / weeks_remaining) if weeks_remaining > 0 else 0.0
    contacts_needed_per_week = (
        deals_per_week / eff_conversion_rate if eff_conversion_rate > 0 else 0.0
    )
    daily_outreach_target = contacts_needed_per_week / 5.0
    outreach_formula_caption = (
        f"{math.ceil(deals_needed)} deals needed ÷ {weeks_remaining:.1f} weeks "
        f"÷ {eff_conversion_rate * 100:.2f}% conversion = {contacts_needed_per_week:.1f} contacts/week"
    )

    week_start = today - dt.timedelta(days=today.weekday())
    contacted_this_week = sum(
        1
        for l in leads
        if (_to_date(l.get("date_contacted")) or dt.date.min) >= week_start
    )
    contacted_today = sum(
        1
        for l in leads
        if _to_date(l.get("date_contacted")) == today
    )

    # Consistent status dot colors across all cards
    pace_color = _pace_color(pace_diff_pct)
    outreach_pct_diff = (
        ((contacted_this_week - contacts_needed_per_week) / contacts_needed_per_week * 100.0)
        if contacts_needed_per_week > 0
        else 0.0
    )
    outreach_color = _pace_color(outreach_pct_diff)
    forecast_pct_diff = (
        (( (cash_earned / elapsed_days * total_span_days) - goal_amount) / goal_amount * 100.0)
        if goal_amount > 0 and elapsed_days > 0
        else -100.0
    )
    forecast_color = _pace_color(forecast_pct_diff)
    pipeline_color = "green" if open_pipeline_value >= req_weekly else ("amber" if open_pipeline_value > 0 else pace_color)

    # Forecast
    daily_pace = cash_earned / elapsed_days if elapsed_days > 0 else 0.0
    projected_total_at_pace = daily_pace * total_span_days
    negotiating_value = sum(
        float(l.get("deal_value") or 0.0)
        for l in leads
        if l.get("status") == "negotiating"
    )
    projected_pipeline_rev = negotiating_value * eff_win_rate

    # Milestones chronological check
    paid_events: list[tuple[dt.date, float]] = []
    for l in leads:
        amt = float(l.get("amount_paid") or 0.0)
        if amt > 0:
            pdate = _to_date(l.get("payment_date")) or _to_date(l.get("date_found")) or today
            paid_events.append((pdate, amt))
    paid_events.sort(key=lambda x: x[0])

    milestones: list[dict[str, Any]] = []
    for target in milestones_targets:
        running = 0.0
        reached_date: str | None = None
        for pdate, amt in paid_events:
            running += amt
            if running >= target:
                reached_date = pdate.isoformat()
                break
        milestones.append(
            {
                "target": target,
                "reached": reached_date is not None,
                "date_reached": reached_date,
            }
        )

    return {
        "goal_amount": goal_amount,
        "deadline": deadline.isoformat(),
        "cash_earned": cash_earned,
        "remaining": remaining,
        "pct_complete": pct_complete,
        "open_pipeline_value": open_pipeline_value,
        "total_deal_value": total_deal_value,
        "outstanding_payments": outstanding_payments,
        "days_remaining": days_remaining,
        "req_weekly": req_weekly,
        "req_monthly": req_monthly,
        "expected_by_now": expected_by_now,
        "pace_diff": pace_diff,
        "pace_diff_pct": pace_diff_pct,
        "is_getting_started": is_getting_started,
        "days_of_data": days_of_data,
        "is_behind_warning": is_behind_warning,
        "behind_warn_pct": behind_warn_pct,
        "pace_color": pace_color,
        "outreach_color": outreach_color,
        "forecast_color": forecast_color,
        "pipeline_color": pipeline_color,
        "n_found": len(leads),
        "n_contacted": n_contacted,
        "n_replied": n_replied,
        "n_won": n_won,
        "real_reply_rate": real_reply_rate,
        "real_reply_to_deal_rate": real_reply_to_deal_rate,
        "real_win_rate": real_win_rate,
        "real_avg_deal": real_avg_deal,
        "eff_reply_rate": eff_reply_rate,
        "eff_reply_to_deal_rate": eff_reply_to_deal_rate,
        "eff_conversion_rate": eff_conversion_rate,
        "eff_win_rate": eff_win_rate,
        "eff_avg_deal": eff_avg_deal,
        "reply_rate_source": reply_rate_source,
        "reply_to_deal_source": reply_to_deal_source,
        "avg_deal_source": avg_deal_source,
        "using_default_rates": using_default_rates,
        "deals_needed": deals_needed,
        "weeks_remaining": weeks_remaining,
        "deals_per_week": deals_per_week,
        "contacts_needed_per_week": contacts_needed_per_week,
        "daily_outreach_target": daily_outreach_target,
        "outreach_formula_caption": outreach_formula_caption,
        "contacted_this_week": contacted_this_week,
        "contacted_today": contacted_today,
        "projected_total_at_pace": projected_total_at_pace,
        "projected_pipeline_rev": projected_pipeline_rev,
        "milestones": milestones,
    }


def compute_offer_breakdown(
    leads: list[dict[str, Any]],
    remaining_goal: float,
    default_avg_deal: float = 400.0,
) -> pd.DataFrame:
    """Break down revenue, clients won, avg deal size, win rate, and whole-number deals needed by offer type."""
    rows: list[dict[str, Any]] = []
    for offer in VALID_OFFER_TYPES:
        subset = [l for l in leads if (l.get("offer_type") or "other") == offer]
        contacted = [
            l for l in subset if l.get("status") in ("contacted", "replied", "negotiating", "won", "lost")
        ]
        won = [l for l in subset if l.get("status") == "won"]
        rev = sum(float(l.get("amount_paid") or 0.0) for l in subset)
        deal_vals = [float(l.get("deal_value") or l.get("amount_paid") or 0.0) for l in won]
        avg_deal = (sum(deal_vals) / len(deal_vals)) if deal_vals and sum(deal_vals) > 0 else 0.0
        win_rate = (len(won) / len(contacted) * 100.0) if contacted else 0.0

        basis = avg_deal if avg_deal > 0 else default_avg_deal
        clients_needed = math.ceil(remaining_goal / basis) if remaining_goal > 0 and basis > 0 else 0
        avg_deal_label = f"Avg ${avg_deal:,.0f}" if avg_deal > 0 else "No deals yet"

        rows.append(
            {
                "Offer Type": offer,
                "Revenue ($)": round(rev, 2),
                "Clients Won": len(won),
                "Avg Deal ($)": round(avg_deal, 2),
                "Avg Deal Label": avg_deal_label,
                "Win Rate (%)": round(win_rate, 1),
                "Clients Needed to Goal": int(clients_needed),
            }
        )
    return pd.DataFrame(rows)


def compute_monthly_revenue(leads: list[dict[str, Any]]) -> pd.DataFrame:
    """Aggregate cash received (amount_paid) by YYYY-MM."""
    buckets: dict[str, float] = {}
    for l in leads:
        amt = float(l.get("amount_paid") or 0.0)
        if amt <= 0:
            continue
        pdate = _to_date(l.get("payment_date")) or _to_date(l.get("date_found"))
        if not pdate:
            continue
        ym = pdate.strftime("%Y-%m")
        buckets[ym] = buckets.get(ym, 0.0) + amt

    if not buckets:
        return pd.DataFrame(columns=["Month", "Revenue"])

    df = pd.DataFrame(sorted(buckets.items()), columns=["Month", "Revenue"])
    return df


def compute_persona_performance(leads: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Compute reply rate and win rate by client_type and size_tier."""
    def _group(field: str, keys: tuple[str, ...]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for k in keys:
            sub = [l for l in leads if (l.get(field) or "other") == k]
            contacted = [l for l in sub if l.get("status") in ("contacted", "replied", "negotiating", "won", "lost")]
            replied = [l for l in sub if l.get("status") in ("replied", "negotiating", "won")]
            won = [l for l in sub if l.get("status") == "won"]
            rev = sum(float(l.get("amount_paid") or 0.0) for l in sub)
            n_c = len(contacted)
            rows.append(
                {
                    "Category": k,
                    "Leads": len(sub),
                    "Contacted": n_c,
                    "Reply Rate (%)": round((len(replied) / n_c * 100.0) if n_c else 0.0, 1),
                    "Win Rate (%)": round((len(won) / n_c * 100.0) if n_c else 0.0, 1),
                    "Revenue ($)": round(rev, 2),
                }
            )
        return rows

    return {
        "by_client_type": _group("client_type", ("coach", "saas", "youtuber", "agency", "other")),
        "by_size_tier": _group("size_tier", ("sweet_spot", "too_small", "too_big")),
    }
