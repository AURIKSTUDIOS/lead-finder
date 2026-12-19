"""SQLite database management, CSV export, and daily rolling backups."""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

VALID_STATUSES = (
    "new",
    "contacted",
    "replied - interested",
    "replied - not now",
    "replied - no thanks",
    "replied - question",
    "negotiating",
    "won",
    "lost",
    "closed - no reply",
)
# Legacy rows used a single "replied" status; they are migrated to "replied - question".
LEGACY_REPLIED_STATUS = "replied"
REPLY_STATUSES = (
    "replied - interested",
    "replied - not now",
    "replied - no thanks",
    "replied - question",
    "negotiating",
    "won",
)
POSITIVE_REPLY_STATUSES = ("replied - interested",)
CONTACTED_STATUSES = tuple(s for s in VALID_STATUSES if s not in ("new",))
VALID_OFFER_TYPES = ("VSL", "SaaS video", "social content", "other")
VALID_PERSONA_FITS = ("best_fit", "ok", "poor")
VALID_CLIENT_TYPES = ("coach", "saas", "youtuber", "agency", "other")
VALID_SIZE_TIERS = ("too_small", "sweet_spot", "too_big")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_found TEXT NOT NULL,
    platform TEXT NOT NULL,
    name_handle TEXT NOT NULL,
    link TEXT NOT NULL UNIQUE,
    followers_subscribers INTEGER,
    niche TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    budget_signals TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    suggested_opening_line TEXT DEFAULT '',
    source_query TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    date_contacted TEXT,
    follow_up_date TEXT,
    offer_type TEXT DEFAULT 'other',
    deal_value REAL DEFAULT 0.0,
    amount_paid REAL DEFAULT 0.0,
    payment_date TEXT,
    notes TEXT DEFAULT '',
    is_sample INTEGER NOT NULL DEFAULT 0,
    persona_fit TEXT DEFAULT 'ok',
    client_type TEXT DEFAULT 'other',
    size_tier TEXT DEFAULT 'sweet_spot',
    likely_budget_400_plus INTEGER NOT NULL DEFAULT 0,
    budget_estimate TEXT DEFAULT 'medium',
    budget_reason TEXT DEFAULT '',
    red_flags TEXT DEFAULT '[]',
    -- O.P.A.G.E. message builder inputs (all additive, with safe defaults)
    observation_text TEXT DEFAULT '',
    problem_text TEXT DEFAULT '',
    asset_text TEXT DEFAULT '',
    custom_guarantee_text TEXT DEFAULT '',
    guarantee_type TEXT DEFAULT 'pay_after_approval',
    guarantee_days INTEGER NOT NULL DEFAULT 5,
    guarantee_discount_pct INTEGER NOT NULL DEFAULT 20,
    guarantee_revisions INTEGER NOT NULL DEFAULT 3,
    followup_new_value TEXT DEFAULT '',
    followup_sent_date TEXT,
    message_word_count INTEGER NOT NULL DEFAULT 0,
    -- X warm-up tracker
    warmup_replies_count INTEGER NOT NULL DEFAULT 0,
    warmup_started_at TEXT,
    last_warmup_at TEXT,
    warmup_liked INTEGER NOT NULL DEFAULT 0,
    warmup_replied INTEGER NOT NULL DEFAULT 0,
    warmup_quote_posted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_platform ON leads(platform);
CREATE INDEX IF NOT EXISTS idx_leads_date_found ON leads(date_found);
CREATE INDEX IF NOT EXISTS idx_leads_name_handle ON leads(name_handle);
CREATE INDEX IF NOT EXISTS idx_leads_follow_up_date ON leads(follow_up_date);
"""

MIGRATION_COLUMNS = {
    "persona_fit": "TEXT DEFAULT 'ok'",
    "client_type": "TEXT DEFAULT 'other'",
    "size_tier": "TEXT DEFAULT 'sweet_spot'",
    "likely_budget_400_plus": "INTEGER NOT NULL DEFAULT 0",
    "budget_estimate": "TEXT DEFAULT 'medium'",
    "budget_reason": "TEXT DEFAULT ''",
    "red_flags": "TEXT DEFAULT '[]'",
    "observation_text": "TEXT DEFAULT ''",
    "problem_text": "TEXT DEFAULT ''",
    "asset_text": "TEXT DEFAULT ''",
    "custom_guarantee_text": "TEXT DEFAULT ''",
    "guarantee_type": "TEXT DEFAULT 'pay_after_approval'",
    "guarantee_days": "INTEGER NOT NULL DEFAULT 5",
    "guarantee_discount_pct": "INTEGER NOT NULL DEFAULT 20",
    "guarantee_revisions": "INTEGER NOT NULL DEFAULT 3",
    "followup_new_value": "TEXT DEFAULT ''",
    "followup_sent_date": "TEXT",
    "message_word_count": "INTEGER NOT NULL DEFAULT 0",
    "warmup_replies_count": "INTEGER NOT NULL DEFAULT 0",
    "warmup_started_at": "TEXT",
    "last_warmup_at": "TEXT",
    "warmup_liked": "INTEGER NOT NULL DEFAULT 0",
    "warmup_replied": "INTEGER NOT NULL DEFAULT 0",
    "warmup_quote_posted": "INTEGER NOT NULL DEFAULT 0",
}


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> None:
    """Initialize the schema, add missing columns, and migrate legacy reply statuses.

    All migrations are additive/idempotent. The caller is responsible for backing up
    the database file before schema changes (the app ships a pre-migration backup).
    """
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        existing = {
            r["name"] for r in conn.execute("PRAGMA table_info(leads)").fetchall()
        }
        for col, col_def in MIGRATION_COLUMNS.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE leads ADD COLUMN {col} {col_def}")
        # Preserve old rows: a generic "replied" becomes the neutral question bucket.
        conn.execute(
            "UPDATE leads SET status = ? WHERE status = ?",
            ("replied - question", LEGACY_REPLIED_STATUS),
        )
        conn.commit()


def clean_research_observations(db_path: str | Path) -> int:
    """One-time cleanup: blank observation_text copied from private research fields.

    Idempotent — once the values are blank there is nothing left to clear. No lead
    rows are deleted and no columns are added, renamed or dropped.
    """
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT id, observation_text, reason, budget_reason, budget_signals, "
            "notes, suggested_opening_line FROM leads "
            "WHERE observation_text IS NOT NULL AND observation_text <> ''"
        ).fetchall()
        cleared = 0
        for row in rows:
            obs = re.sub(r"\s+", " ", str(row["observation_text"] or "").strip().lower())
            if not obs:
                continue
            sources = [
                re.sub(r"\s+", " ", str(row[field] or "").strip().lower())
                for field in ("reason", "budget_reason", "budget_signals", "notes", "suggested_opening_line")
            ]
            match = any(
                src and (obs == src or (len(src) >= 20 and src in obs) or (len(obs) >= 20 and obs in src))
                for src in sources
            )
            if match:
                conn.execute("UPDATE leads SET observation_text = '' WHERE id = ?", (row["id"],))
                cleared += 1
        conn.commit()
        return cleared
    finally:
        conn.close()


def is_hot_lead(lead: dict[str, Any]) -> bool:
    """Return True if lead matches the Ideal Client Persona hot-lead criteria."""
    return (
        lead.get("persona_fit") in ("best_fit", "ok")
        and lead.get("size_tier") == "sweet_spot"
        and bool(lead.get("likely_budget_400_plus"))
    )


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def insert_lead(db_path: str | Path, lead: dict[str, Any]) -> int | None:
    """Insert a lead, ignoring duplicates by link. Returns row id or None if duplicate."""
    init_db(db_path)
    now = _now_iso()
    today = dt.date.today().isoformat()

    status = lead.get("status", "new")
    if status not in VALID_STATUSES:
        status = "new"

    offer_type = lead.get("offer_type", "other") or "other"
    if offer_type not in VALID_OFFER_TYPES:
        offer_type = "other"

    persona_fit = lead.get("persona_fit", "ok") or "ok"
    if persona_fit not in VALID_PERSONA_FITS:
        persona_fit = "ok"

    client_type = lead.get("client_type", "other") or "other"
    if client_type not in VALID_CLIENT_TYPES:
        client_type = "other"

    size_tier = lead.get("size_tier", "sweet_spot") or "sweet_spot"
    if size_tier not in VALID_SIZE_TIERS:
        size_tier = "sweet_spot"

    red_flags = lead.get("red_flags", [])
    if isinstance(red_flags, list):
        red_flags_json = json.dumps(red_flags)
    else:
        red_flags_json = str(red_flags or "[]")

    params = (
        lead.get("date_found") or today,
        lead.get("platform", "Other"),
        lead.get("name_handle", "Unknown"),
        lead["link"],
        lead.get("followers_subscribers"),
        lead.get("niche", ""),
        int(lead.get("score") or 0),
        lead.get("budget_signals", ""),
        lead.get("reason", ""),
        lead.get("suggested_opening_line", ""),
        lead.get("source_query", ""),
        status,
        lead.get("date_contacted") or None,
        lead.get("follow_up_date") or None,
        offer_type,
        float(lead.get("deal_value") or 0.0),
        float(lead.get("amount_paid") or 0.0),
        lead.get("payment_date") or None,
        lead.get("notes", ""),
        1 if lead.get("is_sample") else 0,
        persona_fit,
        client_type,
        size_tier,
        1 if lead.get("likely_budget_400_plus") else 0,
        str(lead.get("budget_estimate") or "medium"),
        str(lead.get("budget_reason") or ""),
        red_flags_json,
        str(lead.get("observation_text") or ""),
        str(lead.get("problem_text") or ""),
        str(lead.get("asset_text") or ""),
        str(lead.get("custom_guarantee_text") or ""),
        str(lead.get("guarantee_type") or "pay_after_approval"),
        int(lead.get("guarantee_days") or 5),
        int(lead.get("guarantee_discount_pct") or 20),
        int(lead.get("guarantee_revisions") or 3),
        str(lead.get("followup_new_value") or ""),
        lead.get("followup_sent_date") or None,
        int(lead.get("message_word_count") or 0),
        int(lead.get("warmup_replies_count") or 0),
        lead.get("warmup_started_at") or None,
        lead.get("last_warmup_at") or None,
        1 if lead.get("warmup_liked") else 0,
        1 if lead.get("warmup_replied") else 0,
        1 if lead.get("warmup_quote_posted") else 0,
        now,
        now,
    )

    sql = """
    INSERT OR IGNORE INTO leads (
        date_found, platform, name_handle, link, followers_subscribers,
        niche, score, budget_signals, reason, suggested_opening_line,
        source_query, status, date_contacted, follow_up_date, offer_type,
        deal_value, amount_paid, payment_date, notes, is_sample,
        persona_fit, client_type, size_tier, likely_budget_400_plus,
        budget_estimate, budget_reason, red_flags,
        observation_text, problem_text, asset_text, custom_guarantee_text,
        guarantee_type, guarantee_days, guarantee_discount_pct, guarantee_revisions,
        followup_new_value, followup_sent_date, message_word_count,
        warmup_replies_count, warmup_started_at, last_warmup_at,
        warmup_liked, warmup_replied, warmup_quote_posted,
        created_at, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    with get_connection(db_path) as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid if cur.rowcount > 0 else None


def update_lead(db_path: str | Path, lead_id: int, updates: dict[str, Any]) -> None:
    """Update editable fields on an existing lead."""
    allowed = {
        "status",
        "date_contacted",
        "follow_up_date",
        "offer_type",
        "deal_value",
        "amount_paid",
        "payment_date",
        "notes",
        "niche",
        "score",
        "suggested_opening_line",
        # O.P.A.G.E. builder inputs
        "observation_text",
        "problem_text",
        "asset_text",
        "custom_guarantee_text",
        "guarantee_type",
        "guarantee_days",
        "guarantee_discount_pct",
        "guarantee_revisions",
        "followup_new_value",
        "followup_sent_date",
        "message_word_count",
        # X warm-up tracker
        "warmup_replies_count",
        "warmup_started_at",
        "last_warmup_at",
        "warmup_liked",
        "warmup_replied",
        "warmup_quote_posted",
    }
    clean = {k: v for k, v in updates.items() if k in allowed}
    if not clean:
        return

    clean["updated_at"] = _now_iso()
    set_clause = ", ".join(f"{col} = ?" for col in clean)
    values = list(clean.values()) + [lead_id]

    with get_connection(db_path) as conn:
        conn.execute(f"UPDATE leads SET {set_clause} WHERE id = ?", values)
        conn.commit()


def delete_lead(db_path: str | Path, lead_id: int) -> None:
    """Delete a single lead by id."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        conn.commit()


def delete_sample_leads(db_path: str | Path) -> int:
    """Delete all rows marked is_sample = 1. Returns number of deleted rows."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM leads WHERE is_sample = 1")
        conn.commit()
        return cur.rowcount


def list_leads(db_path: str | Path) -> list[dict[str, Any]]:
    """Return all leads ranked by score desc, likely_budget_400_plus desc, date_found desc."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM leads ORDER BY score DESC, likely_budget_400_plus DESC, date_found DESC, id DESC"
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["red_flags"] = json.loads(d.get("red_flags") or "[]")
        except Exception:
            d["red_flags"] = []
        d["likely_budget_400_plus"] = bool(d.get("likely_budget_400_plus"))
        out.append(d)
    return out


def get_seen_links_and_authors(db_path: str | Path) -> tuple[set[str], set[str]]:
    """Return existing links and normalized (platform, name_handle) keys for deduplication."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT link, platform, name_handle FROM leads").fetchall()
    links = {r["link"].strip() for r in rows if r["link"]}
    authors = {
        f"{(r['platform'] or '').lower()}::{(r['name_handle'] or '').strip().lower()}"
        for r in rows
        if r["name_handle"]
    }
    return links, authors


def export_csv(db_path: str | Path, csv_path: str | Path) -> Path:
    """Export all leads from SQLite to a CSV file."""
    rows = list_leads(db_path)
    out = Path(csv_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "id",
        "date_found",
        "platform",
        "name_handle",
        "link",
        "followers_subscribers",
        "niche",
        "score",
        "budget_signals",
        "reason",
        "suggested_opening_line",
        "source_query",
        "status",
        "date_contacted",
        "follow_up_date",
        "offer_type",
        "deal_value",
        "amount_paid",
        "payment_date",
        "notes",
        "is_sample",
        "observation_text",
        "problem_text",
        "asset_text",
        "custom_guarantee_text",
        "guarantee_type",
        "guarantee_days",
        "guarantee_discount_pct",
        "guarantee_revisions",
        "followup_new_value",
        "followup_sent_date",
        "message_word_count",
        "warmup_replies_count",
        "warmup_started_at",
        "last_warmup_at",
        "warmup_liked",
        "warmup_replied",
        "warmup_quote_posted",
    ]
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return out


def backup_database(
    db_path: str | Path, backup_dir: str | Path, keep_backups: int = 7
) -> Path | None:
    """Create a daily SQLite backup and retain only the most recent `keep_backups` files."""
    src = Path(db_path)
    if not src.exists():
        return None

    bdir = Path(backup_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    today_str = dt.date.today().isoformat()
    dest = bdir / f"leads_{today_str}.db"

    with sqlite3.connect(str(src)) as src_conn, sqlite3.connect(str(dest)) as dst_conn:
        src_conn.backup(dst_conn)

    backups = sorted(bdir.glob("leads_*.db"), key=lambda p: p.name, reverse=True)
    for old in backups[keep_backups:]:
        old.unlink(missing_ok=True)

    return dest
