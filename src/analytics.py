"""Goal pacing, backward outreach math, forecasts, milestones, and offer-type analytics."""

from __future__ import annotations

import datetime as dt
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
    default_reply_rate = float(defaults.get("reply_rate", 0.10))
    default_win_rate = float(defaults.get("win_rate", 0.20))
    default_avg_deal = float(defaults.get("avg_deal_size", 500.0))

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
    expected_by_now = goal_amount * (elapsed_days / total_span_days)
    pace_diff = cash_earned - expected_by_now
    pace_diff_pct = (pace_diff / expected_by_now * 100.0) if expected_by_now > 0 else 0.0
    is_behind_warning = pace_diff_pct < -behind_warn_pct

    # Funnel rates (fallback to defaults until enough real data)
    contacted_leads = [
        l for l in leads if l.get("status") in ("contacted", "replied", "negotiating", "won", "lost")
    ]
    replied_leads = [l for l in leads if l.get("status") in ("replied", "negotiating", "won")]
    won_leads = [l for l in leads if l.get("status") == "won"]

    n_contacted = len(contacted_leads)
    n_replied = len(replied_leads)
    n_won = len(won_leads)

    real_reply_rate = (n_replied / n_contacted) if n_contacted > 0 else 0.0
    real_win_rate = (n_won / n_contacted) if n_contacted > 0 else 0.0
    won_deals = [float(l.get("deal_value") or l.get("amount_paid") or 0.0) for l in won_leads]
    real_avg_deal = (sum(won_deals) / len(won_deals)) if won_deals and sum(won_deals) > 0 else 0.0

    using_default_rates = n_contacted < 5 or n_won == 0
    eff_reply_rate = default_reply_rate if n_contacted < 5 else max(0.01, real_reply_rate)
    eff_win_rate = default_win_rate if (n_contacted < 5 or n_won == 0) else max(0.01, real_win_rate)
    eff_avg_deal = default_avg_deal if real_avg_deal <= 0 else real_avg_deal

    # Working backwards: weekly outreach needed
    expected_rev_per_contact = eff_win_rate * eff_avg_deal
    contacts_needed_per_week = (
        req_weekly / expected_rev_per_contact if expected_rev_per_contact > 0 else 0.0
    )

    week_start = today - dt.timedelta(days=today.weekday())
    contacted_this_week = sum(
        1
        for l in leads
        if (_to_date(l.get("date_contacted")) or dt.date.min) >= week_start
    )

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
        "is_behind_warning": is_behind_warning,
        "behind_warn_pct": behind_warn_pct,
        "n_found": len(leads),
        "n_contacted": n_contacted,
        "n_replied": n_replied,
        "n_won": n_won,
        "real_reply_rate": real_reply_rate,
        "real_win_rate": real_win_rate,
        "real_avg_deal": real_avg_deal,
        "eff_reply_rate": eff_reply_rate,
        "eff_win_rate": eff_win_rate,
        "eff_avg_deal": eff_avg_deal,
        "using_default_rates": using_default_rates,
        "contacts_needed_per_week": contacts_needed_per_week,
        "contacted_this_week": contacted_this_week,
        "projected_total_at_pace": projected_total_at_pace,
        "projected_pipeline_rev": projected_pipeline_rev,
        "milestones": milestones,
    }


def compute_offer_breakdown(
    leads: list[dict[str, Any]],
    remaining_goal: float,
    default_avg_deal: float = 500.0,
) -> pd.DataFrame:
    """Break down revenue, clients won, avg deal size, win rate, and clients needed by offer type."""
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
        clients_needed = (remaining_goal / basis) if remaining_goal > 0 and basis > 0 else 0.0

        rows.append(
            {
                "Offer Type": offer,
                "Revenue ($)": round(rev, 2),
                "Clients Won": len(won),
                "Avg Deal ($)": round(avg_deal, 2),
                "Win Rate (%)": round(win_rate, 1),
                "Clients Needed to Goal": round(clients_needed, 1),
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
