"""Daily lead-finding CLI pipeline."""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import time
from typing import Any

from .config import load_config
from .db import (
    backup_database,
    export_csv,
    get_seen_links_and_authors,
    init_db,
    insert_lead,
)
from .filters import filter_candidates
from .notifier import notify_telegram
from .scorer import score_candidate
from .seed import clear_sample_data, seed_sample_data
from .sources import PostCache, search_x, search_youtube

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("lead_finder")


def _fallback_score(candidate: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback used only when --no-llm is explicitly passed."""
    text = f"{candidate.get('title', '')} {candidate.get('text', '')}".lower()
    high_intent = any(
        k in text
        for k in ("looking for a video editor", "hiring", "need a video editor", "vsl", "clipper")
    )
    return {
        "is_real_lead": True,
        "score": 7 if high_intent else 5,
        "persona_fit": "best_fit" if high_intent else "ok",
        "client_type": "saas" if "saas" in text else ("coach" if "vsl" in text or "coach" in text else "youtuber"),
        "size_tier": "sweet_spot",
        "likely_budget_400_plus": high_intent,
        "budget_estimate": "medium" if high_intent else "low",
        "budget_reason": "Heuristic estimate (--no-llm mode).",
        "red_flags": [],
        "niche": "Creator / Brand",
        "offer_type": "VSL" if "vsl" in text else ("SaaS video" if "saas" in text else "social content"),
        "budget_signals": "Unchecked (--no-llm mode)",
        "reason": "Matched search query; LLM scoring skipped via --no-llm.",
        "suggested_opening_line": f"Hey {candidate.get('name_handle', 'there')}, saw your recent post/video—happy to share a quick edit idea if you're still looking for help.",
    }


def run_pipeline(
    *,
    config_path: str | None = None,
    dry_run: bool = False,
    skip_x: bool = False,
    skip_youtube: bool = False,
    no_llm: bool = False,
) -> dict[str, Any]:
    """Execute the search -> filter -> score -> save -> notify pipeline."""
    cfg = load_config(config_path)
    db_cfg = cfg["database"]
    search_cfg = cfg["search"]
    filter_cfg = cfg["filters"]
    scoring_cfg = cfg["scoring"]

    db_path = db_cfg["path"]
    init_db(db_path)

    cache = PostCache(db_cfg["cache_path"])
    seen_links, seen_authors = get_seen_links_and_authors(db_path)

    limit = int(search_cfg.get("max_results_per_query", 10))
    min_delay = float(search_cfg.get("min_delay_seconds", 10))
    max_delay = float(search_cfg.get("max_delay_seconds", 18))

    raw_candidates: list[dict[str, Any]] = []
    warnings: list[str] = []

    if not skip_x:
        x_items, x_err = search_x(
            search_cfg.get("x_queries", []),
            limit=limit,
            min_delay=min_delay,
            max_delay=max_delay,
            cache=cache,
        )
        raw_candidates.extend(x_items)
        if x_err:
            warnings.append(x_err)

    if not skip_youtube:
        yt_items, yt_err = search_youtube(
            search_cfg.get("youtube_queries", []),
            limit=limit,
            min_delay=min_delay,
            max_delay=max_delay,
            cache=cache,
        )
        raw_candidates.extend(yt_items)
        if yt_err:
            warnings.append(yt_err)

    filtered = filter_candidates(
        raw_candidates,
        lookback_days=int(search_cfg.get("lookback_days", 7)),
        negative_terms=filter_cfg.get("negative_terms", []),
        negative_budget_terms=filter_cfg.get("negative_budget_terms", []),
        persona_cfg=cfg.get("persona", {}),
        exclude_retweets=bool(filter_cfg.get("exclude_retweets", True)),
        exclude_replies=bool(filter_cfg.get("exclude_replies", True)),
        seen_links=seen_links,
        seen_authors=seen_authors,
    )

    max_eval = int(scoring_cfg.get("max_candidates_per_run", 40))
    to_score = filtered[:max_eval]

    logger.info(
        "Raw=%d | After filters=%d | Scoring=%d",
        len(raw_candidates),
        len(filtered),
        len(to_score),
    )

    qualified_leads: list[dict[str, Any]] = []
    today = dt.date.today().isoformat()
    persona_cfg = cfg.get("persona", {})
    llm_delay = float(scoring_cfg.get("llm_delay_seconds", 4.0))
    saved = 0

    for idx, cand in enumerate(to_score):
        if not no_llm and idx > 0 and llm_delay > 0:
            time.sleep(llm_delay)
        scored = _fallback_score(cand) if no_llm else score_candidate(cand, persona_cfg=persona_cfg)
        if not scored:
            # Do not cache unscored candidates so a transient API error can be retried later.
            continue
        # Persist progress immediately so a slow or interrupted run never loses scored work.
        cache.add_many([cand["link"]])
        cache.save()

        if not scored.get("is_real_lead"):
            logger.debug("Rejected by LLM: %s (%s)", cand["link"], scored.get("reason"))
            continue

        lead_record = {
            "date_found": today,
            "platform": cand["platform"],
            "name_handle": cand["name_handle"],
            "link": cand["link"],
            "followers_subscribers": cand.get("followers_subscribers"),
            "niche": scored["niche"],
            "score": scored["score"],
            "persona_fit": scored.get("persona_fit", "ok"),
            "client_type": scored.get("client_type", "other"),
            "size_tier": scored.get("size_tier", "sweet_spot"),
            "likely_budget_400_plus": scored.get("likely_budget_400_plus", False),
            "budget_estimate": scored.get("budget_estimate", "medium"),
            "budget_reason": scored.get("budget_reason", ""),
            "red_flags": scored.get("red_flags", []),
            "budget_signals": scored["budget_signals"],
            "reason": scored["reason"],
            "suggested_opening_line": scored["suggested_opening_line"],
            "source_query": cand["source_query"],
            "status": "new",
            "offer_type": scored.get("offer_type", "other"),
        }
        qualified_leads.append(lead_record)
        if not dry_run and insert_lead(db_path, lead_record) is not None:
            saved += 1

    qualified_leads.sort(
        key=lambda x: (int(x.get("score") or 0), bool(x.get("likely_budget_400_plus"))),
        reverse=True,
    )

    if dry_run:
        print("\n=== DRY RUN RESULTS (not saved, no notifications sent) ===")
        if warnings:
            for w in warnings:
                print(f"[WARN] {w}")
        print(
            f"Scanned {len(raw_candidates)} raw -> {len(filtered)} filtered -> {len(qualified_leads)} qualified leads:\n"
        )
        for idx, lead in enumerate(qualified_leads, 1):
            print(
                f"{idx}. [{lead['score']}/10] {lead['platform']} | {lead['name_handle']} "
                f"({lead['niche']} / {lead['offer_type']})\n"
                f"   Query: {lead['source_query']}\n"
                f"   Why:   {lead['reason']}\n"
                f"   Link:  {lead['link']}\n"
                f"   Open:  {lead['suggested_opening_line']}\n"
            )
        return {
            "raw": len(raw_candidates),
            "filtered": len(filtered),
            "qualified": len(qualified_leads),
            "saved": 0,
            "notified": 0,
            "warnings": warnings,
        }

    export_csv(db_path, db_cfg["csv_export_path"])
    backup_database(
        db_path,
        db_cfg["backup_dir"],
        keep_backups=int(db_cfg.get("keep_backups", 7)),
    )

    notified = notify_telegram(
        qualified_leads,
        min_score=int(scoring_cfg.get("min_notify_score", 7)),
    )

    logger.info(
        "Done. Saved=%d new leads | Notified=%d | Warnings=%d",
        saved,
        notified,
        len(warnings),
    )
    return {
        "raw": len(raw_candidates),
        "filtered": len(filtered),
        "qualified": len(qualified_leads),
        "saved": saved,
        "notified": notified,
        "warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Freelance Video Editor Lead Finder")
    parser.add_argument("--config", help="Path to config.yaml", default=None)
    parser.add_argument("--dry-run", action="store_true", help="Print results without saving or notifying")
    parser.add_argument("--skip-x", action="store_true", help="Skip X (Twitter) search")
    parser.add_argument("--skip-youtube", action="store_true", help="Skip YouTube search")
    parser.add_argument("--no-llm", action="store_true", help="Use heuristic fallback instead of LLM API")
    parser.add_argument("--seed", action="store_true", help="Seed sample leads & payments for dashboard preview")
    parser.add_argument("--clear-sample", action="store_true", help="Delete all [SAMPLE] leads from database")
    parser.add_argument("--backup-only", action="store_true", help="Run SQLite backup + CSV export only")
    args = parser.parse_args()

    cfg = load_config(args.config)
    db_cfg = cfg["database"]

    if args.seed:
        count = seed_sample_data(db_cfg["path"])
        export_csv(db_cfg["path"], db_cfg["csv_export_path"])
        print(f"Seeded {count} sample leads into {db_cfg['path']}.")
        return

    if args.clear_sample:
        count = clear_sample_data(db_cfg["path"])
        export_csv(db_cfg["path"], db_cfg["csv_export_path"])
        print(f"Removed {count} sample leads from {db_cfg['path']}.")
        return

    if args.backup_only:
        init_db(db_cfg["path"])
        dest = backup_database(
            db_cfg["path"],
            db_cfg["backup_dir"],
            keep_backups=int(db_cfg.get("keep_backups", 7)),
        )
        export_csv(db_cfg["path"], db_cfg["csv_export_path"])
        print(f"Backup created: {dest}")
        return

    run_pipeline(
        config_path=args.config,
        dry_run=args.dry_run,
        skip_x=args.skip_x,
        skip_youtube=args.skip_youtube,
        no_llm=args.no_llm,
    )


if __name__ == "__main__":
    main()
