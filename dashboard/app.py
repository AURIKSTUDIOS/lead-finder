"""Mobile-friendly Streamlit dashboard for Lead Finder & $14k Goal Tracker.
Pro Studio Cockpit: Mode Switch (Daily Outreach vs Revenue Studio), Click-to-Inspect table,
and One-Click Quick Actions in ARTBYJAY (#000000 / #FF1A1A) × Cash App × Apple Glass.
"""

from __future__ import annotations

import datetime as dt
import html
import importlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.config as _src_config
import src.analytics as _src_analytics
import src.messaging as _src_messaging

if not hasattr(_src_config, "save_outreach_settings"):
    importlib.reload(_src_config)
importlib.reload(_src_analytics)
if not hasattr(_src_messaging, "polish_wording"):
    importlib.reload(_src_messaging)

from src.analytics import (
    compute_goal_metrics,
    compute_monthly_revenue,
    compute_offer_breakdown,
    compute_persona_performance,
    compute_reply_quality,
)
from src.config import (
    load_config,
    reset_outreach_settings,
    save_goal_defaults,
    save_outreach_settings,
)
from src.db import (
    CONTACTED_STATUSES,
    POSITIVE_REPLY_STATUSES,
    REPLY_STATUSES,
    VALID_OFFER_TYPES,
    VALID_STATUSES,
    delete_lead,
    clean_research_observations,
    delete_sample_leads,
    export_csv,
    init_db,
    insert_lead,
    is_hot_lead,
    list_leads,
    update_lead,
)
from src.messaging import (
    ASSET_PLACEHOLDER,
    DEFAULT_FOLLOWUP_VALUE,
    DEFAULT_OFFER_ASSETS,
    DEFAULT_OFFER_PROBLEMS,
    DEFAULT_TEMPLATES,
    FOLLOWUP_NOUN_HINT,
    FOLLOWUP_PLACEHOLDER,
    GUARANTEE_LABELS,
    GUARANTEE_NOTE,
    GUARANTEE_TYPES,
    LENGTH_HINT,
    NOUN_PHRASE_HINT,
    OBSERVATION_PLACEHOLDER,
    OUTCOME_WARNING,
    PROBLEM_PLACEHOLDER,
    WATCH_LABEL,
    build_followup_message,
    build_opage_message,
    copy_checklist,
    format_guarantee,
    has_llm_key,
    has_outcome_guarantee,
    is_x_warm,
    longest_field_hint,
    message_warnings,
    polish_wording,
    research_notes_from_lead,
    suggestions_from_lead,
    validate_noun_phrase,
    validate_observation,
    word_count_info,
)
from src.seed import seed_sample_data

st.set_page_config(
    page_title="ARTBYJAY — Lead & Revenue Studio",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    @import url('https://api.fontshare.com/v2/css?f[]=clash-display@400,500,600,700&f[]=satoshi@300,400,500,700&display=swap');
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&display=swap');

    :root {
        --bg: #000000;
        --card: rgba(13, 13, 13, 0.84);
        --crimson: #FF1A1A;
        --crimson-glow: rgba(255, 26, 26, 0.35);
        --cash-green: #00D632;
        --cash-glow: rgba(0, 214, 50, 0.45);
        --border: rgba(255, 255, 255, 0.10);
        --specular: inset 0 1px 0 rgba(255, 255, 255, 0.12);
        --ease: cubic-bezier(0.22, 1, 0.36, 1);
    }

    html, body, [class*="css"] {
        font-family: 'Satoshi', -apple-system, BlinkMacSystemFont, sans-serif;
        font-variant-numeric: tabular-nums;
        -webkit-font-smoothing: antialiased;
    }

    .stApp {
        background:
            radial-gradient(760px circle at 6% -6%, rgba(255, 26, 26, 0.15), transparent 50%),
            radial-gradient(640px circle at 94% 2%, rgba(0, 214, 50, 0.10), transparent 48%),
            #000000;
    }
    .block-container {
        padding-top: 3.2rem;
        padding-bottom: 3rem;
        max-width: 1280px;
    }

    .jay-nav {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.75rem;
        padding: 0.75rem 1.2rem;
        border-radius: 16px;
        background: rgba(13, 13, 13, 0.80);
        backdrop-filter: blur(24px) saturate(180%);
        -webkit-backdrop-filter: blur(24px) saturate(180%);
        border: 1px solid var(--border);
        box-shadow: var(--specular), 0 14px 36px rgba(0, 0, 0, 0.65);
        margin-bottom: 0.9rem;
    }
    .jay-brand { display: flex; align-items: center; gap: 0.8rem; }
    .jay-mark {
        width: 36px; height: 36px; border-radius: 10px;
        background: #FF1A1A;
        display: flex; align-items: center; justify-content: center;
        font-family: 'Clash Display', sans-serif; font-weight: 700; font-size: 1.1rem;
        color: #FFFFFF;
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.35), 0 0 20px var(--crimson-glow);
    }
    .jay-title {
        font-family: 'Clash Display', sans-serif;
        font-size: 1.18rem; font-weight: 600; letter-spacing: -0.02em; color: #FFFFFF; line-height: 1.1;
    }
    .jay-sub { font-size: 0.74rem; color: rgba(255, 255, 255, 0.50); margin-top: 0.08rem; }
    .jay-tag {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.66rem; font-weight: 700; letter-spacing: 0.2em; color: #FFFFFF;
        background: rgba(255, 26, 26, 0.14); border: 1px solid rgba(255, 26, 26, 0.45);
        padding: 0.34rem 0.8rem; border-radius: 999px;
    }

    /* Compact Goal Strip for Daily Outreach Mode */
    .goal-strip {
        display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 1rem;
        background: linear-gradient(90deg, rgba(18, 18, 18, 0.9), rgba(0, 214, 50, 0.08));
        border: 1px solid var(--border); box-shadow: var(--specular);
        border-radius: 14px; padding: 0.7rem 1.15rem; margin-bottom: 1rem;
    }
    .gs-left { display: flex; align-items: baseline; gap: 0.6rem; }
    .gs-cash { font-family: 'Clash Display', sans-serif; font-size: 1.45rem; font-weight: 700; color: #00D632; }
    .gs-goal { font-size: 0.82rem; color: rgba(255, 255, 255, 0.50); }
    .gs-meta { font-family: 'JetBrains Mono', monospace; font-size: 0.74rem; color: rgba(255, 255, 255, 0.75); }

    /* Vault Card */
    .cash-vault {
        background:
            radial-gradient(420px circle at 96% 0%, rgba(0, 214, 50, 0.15), transparent 58%),
            linear-gradient(155deg, rgba(22, 22, 22, 0.90) 0%, rgba(10, 10, 10, 0.95) 100%);
        backdrop-filter: blur(28px) saturate(180%);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 22px;
        padding: 1.45rem 1.65rem;
        box-shadow: var(--specular), 0 20px 50px rgba(0, 0, 0, 0.75);
        margin-bottom: 0.75rem;
    }
    .vault-row-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; }
    .vault-eyebrow {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.7rem; font-weight: 700; letter-spacing: 0.14em;
        color: rgba(255, 255, 255, 0.52); text-transform: uppercase;
    }
    .pace-up, .pace-down {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem; font-weight: 700; padding: 0.24rem 0.68rem; border-radius: 999px;
    }
    .pace-up { color: #00D632; background: rgba(0, 214, 50, 0.12); border: 1px solid rgba(0, 214, 50, 0.4); }
    .pace-down { color: #FF1A1A; background: rgba(255, 26, 26, 0.12); border: 1px solid rgba(255, 26, 26, 0.4); }
    .vault-cash {
        font-family: 'Clash Display', sans-serif;
        font-size: clamp(2.4rem, 4.6vw, 3.5rem);
        font-weight: 700; letter-spacing: -0.04em; color: #FFFFFF;
        margin: 0.4rem 0 0.15rem 0; line-height: 1;
    }
    .vault-cash span {
        font-family: 'Satoshi', sans-serif;
        font-size: 1.1rem; font-weight: 500; color: rgba(255, 255, 255, 0.40); margin-left: 0.3rem;
    }
    .vault-track {
        width: 100%; height: 9px; background: rgba(255, 255, 255, 0.08);
        border-radius: 999px; overflow: hidden; margin: 0.95rem 0 0.95rem 0;
    }
    .vault-fill {
        height: 100%;
        background: linear-gradient(90deg, #00B82B 0%, #00D632 55%, #5BFF83 100%);
        border-radius: 999px; box-shadow: 0 0 18px var(--cash-glow);
    }
    .vault-meta-grid {
        display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.75rem; padding-top: 0.75rem; border-top: 1px solid rgba(255, 255, 255, 0.08);
    }
    .vm-lbl { font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.08em; color: rgba(255, 255, 255, 0.48); }
    .vm-val { font-family: 'Clash Display', sans-serif; font-size: 1.12rem; font-weight: 600; color: #FFFFFF; margin-top: 0.1rem; }

    .bento {
        background: var(--card); backdrop-filter: blur(20px);
        border: 1px solid var(--border); box-shadow: var(--specular), 0 8px 24px rgba(0, 0, 0, 0.45);
        border-radius: 16px; padding: 0.85rem 1rem;
    }
    .bento-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.3rem; }
    .bento-lbl { font-size: 0.68rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: rgba(255, 255, 255, 0.50); }
    .bento-dot { width: 7px; height: 7px; border-radius: 999px; background: #FF1A1A; box-shadow: 0 0 8px var(--crimson-glow); }
    .bento-dot.green { background: #00D632; box-shadow: 0 0 8px var(--cash-glow); }
    .bento-dot.amber { background: #F59E0B; box-shadow: 0 0 8px rgba(245, 158, 11, 0.45); }
    .bento-dot.red { background: #FF1A1A; box-shadow: 0 0 8px var(--crimson-glow); }
    /* Text areas: sensible minimum, vertical resize, never clipped. */
    div[data-testid="stTextArea"] textarea {
        min-height: 96px !important;
        resize: vertical !important;
        line-height: 1.45;
        overflow-y: auto;
    }
    .opener-wrap {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 12px;
        padding: 0.75rem 0.9rem;
        font-size: 0.85rem;
        line-height: 1.45;
        color: #F3F4F6;
        white-space: pre-wrap;
        word-break: break-word;
        overflow-wrap: anywhere;
        margin-bottom: 0.3rem;
    }
    .opener-meta {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.68rem;
        color: rgba(255, 255, 255, 0.48);
        margin-bottom: 0.45rem;
    }
    .bento-val { font-family: 'Clash Display', sans-serif; font-size: 1.38rem; font-weight: 600; color: #FFFFFF; line-height: 1.1; }
    .bento-sub { font-size: 0.72rem; color: rgba(255, 255, 255, 0.48); margin-top: 0.2rem; }

    .ms-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.5rem; margin-top: 0.5rem; }
    .ms-pill {
        background: rgba(255, 255, 255, 0.03); border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px; padding: 0.55rem 0.4rem; text-align: center;
    }
    .ms-pill.done {
        background: linear-gradient(180deg, rgba(0, 214, 50, 0.18) 0%, rgba(0, 214, 50, 0.05) 100%);
        border-color: rgba(0, 214, 50, 0.50);
    }
    .ms-amt { font-family: 'Clash Display', sans-serif; font-weight: 600; font-size: 0.92rem; color: #FFFFFF; }
    .ms-date { font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; color: #00D632; margin-top: 0.1rem; }
    .ms-locked { font-size: 0.62rem; color: rgba(255, 255, 255, 0.35); margin-top: 0.1rem; }

    .offer-card {
        background: var(--card); border: 1px solid var(--border); box-shadow: var(--specular);
        border-radius: 16px; padding: 0.85rem 1rem; margin-bottom: 0.6rem;
    }
    .offer-top { display: flex; justify-content: space-between; align-items: center; font-weight: 700; font-size: 0.84rem; color: #FFFFFF; }
    .offer-won {
        font-family: 'JetBrains Mono', monospace; font-size: 0.68rem;
        color: rgba(255, 255, 255, 0.60); background: rgba(255, 255, 255, 0.07);
        padding: 0.12rem 0.45rem; border-radius: 999px;
    }
    .offer-money { font-family: 'Clash Display', sans-serif; font-size: 1.35rem; font-weight: 600; color: #00D632; margin: 0.3rem 0 0.12rem 0; }
    .offer-detail { font-size: 0.72rem; color: rgba(255, 255, 255, 0.50); }
    .offer-track { height: 4px; background: rgba(255, 255, 255, 0.08); border-radius: 999px; margin-top: 0.55rem; overflow: hidden; }
    .offer-fill { height: 100%; background: linear-gradient(90deg, #FF1A1A, #00D632); border-radius: 999px; }

    .lead-glass {
        background: var(--card); border: 1px solid var(--border); box-shadow: var(--specular);
        border-radius: 14px; padding: 0.8rem 1rem; margin-bottom: 0.5rem;
    }
    .lg-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.4rem; }
    .lg-name { font-family: 'Clash Display', sans-serif; font-weight: 600; font-size: 0.96rem; color: #FFFFFF; }
    .lg-meta { font-size: 0.75rem; color: rgba(255, 255, 255, 0.50); margin-left: 0.4rem; }
    .lg-badge {
        font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; font-weight: 700;
        color: #00D632; background: rgba(0, 214, 50, 0.12); border: 1px solid rgba(0, 214, 50, 0.35);
        padding: 0.18rem 0.55rem; border-radius: 999px;
    }
    .lg-reason { font-size: 0.8rem; color: rgba(255, 255, 255, 0.72); margin-top: 0.25rem; }

    div[data-baseweb="tab-list"] {
        background: rgba(13, 13, 13, 0.88) !important;
        border: 1px solid rgba(255, 255, 255, 0.10) !important;
        border-radius: 999px !important;
        padding: 0.26rem !important;
        gap: 0.22rem !important;
        width: fit-content !important;
        max-width: 100%;
        overflow-x: auto;
    }
    button[data-baseweb="tab"] {
        border-radius: 999px !important; padding: 0.4rem 0.95rem !important;
        font-weight: 600 !important; font-size: 0.82rem !important;
        color: rgba(255, 255, 255, 0.58) !important; background: transparent !important; border: none !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background: #FF1A1A !important; color: #FFFFFF !important;
        box-shadow: 0 2px 14px var(--crimson-glow) !important;
    }
    div[data-baseweb="tab-highlight"] { display: none !important; }

    .stButton > button, .stFormSubmitButton > button { border-radius: 999px !important; font-weight: 600 !important; }
    .stFormSubmitButton > button[kind="primaryFormSubmit"],
    .stButton > button[kind="primary"] {
        background: #FF1A1A !important; color: #FFFFFF !important; border: none !important;
        box-shadow: 0 4px 16px var(--crimson-glow) !important;
    }
    .sec-title {
        font-family: 'Clash Display', sans-serif;
        font-size: 1.05rem; font-weight: 600; color: #FFFFFF; margin: 1.1rem 0 0.55rem 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Keep every text area tall enough for its content at both wide and narrow widths.
components.html(
    """
    <script>
    (function () {
      function resize(t) {
        t.style.height = 'auto';
        t.style.height = Math.max(96, t.scrollHeight + 4) + 'px';
      }
      function fit() {
        try {
          var doc = (window.parent && window.parent.document) ? window.parent.document : document;
          doc.querySelectorAll('[data-testid="stTextArea"] textarea').forEach(function (t) {
            if (!t.dataset.opageFit) {
              t.dataset.opageFit = '1';
              t.style.resize = 'vertical';
              t.addEventListener('input', function () { resize(t); });
            }
            resize(t);
          });
        } catch (e) {}
      }
      fit();
      setInterval(fit, 900);
    })();
    </script>
    """,
    height=0,
)


def _parse_date_safe(val: str | None) -> dt.date | None:
    if not val:
        return None
    try:
        return dt.date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _init_state(key: str, value) -> None:
    """Seed a widget's session state once, without overriding user edits."""
    if key not in st.session_state:
        st.session_state[key] = value


cfg = load_config()
db_cfg = cfg["database"]
goal_cfg = cfg["goal"]
DB_PATH = db_cfg["path"]
CSV_PATH = db_cfg["csv_export_path"]

# Fresh hosts (e.g. Streamlit Community Cloud) start with no local database.
# Seed from the bundled snapshot so the dashboard is never empty.
_SEED_DB = PROJECT_ROOT / "data" / "seed.db"
if not Path(DB_PATH).exists() and _SEED_DB.exists():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_SEED_DB, DB_PATH)

init_db(DB_PATH)
_cleared_research = clean_research_observations(DB_PATH)
leads = list_leads(DB_PATH)
if "research_cleanup_notified" not in st.session_state:
    st.caption(
        f"Research-note cleanup: {_cleared_research} observation field(s) cleared. "
        "Private research notes are never placed in a message."
    )
    st.session_state["research_cleanup_notified"] = True
sample_count = sum(1 for l in leads if l.get("is_sample"))
m = compute_goal_metrics(leads, goal_cfg)

# Editable outreach/message settings (safe defaults from config.yaml).
outreach_cfg = cfg.get("outreach", {}) or {}
msg_templates = {**DEFAULT_TEMPLATES, **(outreach_cfg.get("templates") or {})}
followup_days = int(outreach_cfg.get("followup_days", 5) or 5)
x_dm_soft_cap = int(outreach_cfg.get("daily_x_dm_soft_cap", 25) or 25)

# --- Studio Command Bar ---
st.markdown(
    """
    <div class="jay-nav">
        <div class="jay-brand">
            <div class="jay-mark">J</div>
            <div>
                <div class="jay-title">ARTBYJAY · Lead & Revenue Studio</div>
                <div class="jay-sub">Daily X + YouTube Pipeline · Manual Outreach CRM</div>
            </div>
        </div>
        <div class="jay-tag">EDIT. MOTION. STORY.</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Mode Switch + Sample Controls Row
mode_col, sample_col = st.columns([2.2, 1.8])
with mode_col:
    studio_mode = st.radio(
        "View Mode",
        ["⚡ Daily Outreach (Action First)", "📊 Revenue Studio (Full Analytics)"],
        horizontal=True,
        label_visibility="collapsed",
    )
with sample_col:
    if sample_count > 0:
        if st.button(f"🗑️ Clear {sample_count} Sample Leads", use_container_width=True):
            deleted = delete_sample_leads(DB_PATH)
            export_csv(DB_PATH, CSV_PATH)
            st.success(f"Deleted {deleted} sample leads.")
            st.rerun()
    elif not leads:
        if st.button("✨ Load Sample Data", use_container_width=True):
            seed_sample_data(DB_PATH)
            export_csv(DB_PATH, CSV_PATH)
            st.rerun()

# Collapsible Funnel Assumptions (persisted to config.yaml)
with st.expander("⚙️ Funnel assumptions", expanded=False):
    cur_defaults = goal_cfg.get("defaults", {})
    with st.form("funnel_assumptions_form"):
        fa1, fa2, fa3 = st.columns(3)
        in_avg_deal = fa1.number_input(
            "Average Deal Value ($)",
            min_value=50.0,
            step=50.0,
            value=float(cur_defaults.get("avg_deal_size", 400.0)),
        )
        in_reply_pct = fa2.number_input(
            "Positive Reply Rate (%)",
            min_value=1.0,
            max_value=100.0,
            step=1.0,
            value=round(float(cur_defaults.get("reply_rate", 0.06)) * 100.0, 1),
        )
        in_r2d_pct = fa3.number_input(
            "Positive → Deal Rate (%)",
            min_value=1.0,
            max_value=100.0,
            step=1.0,
            value=round(
                float(cur_defaults.get("reply_to_deal_rate", cur_defaults.get("win_rate", 0.30))) * 100.0,
                1,
            ),
        )
        if st.form_submit_button("💾 Save Funnel Assumptions", type="primary"):
            save_goal_defaults(
                avg_deal_size=in_avg_deal,
                reply_rate=in_reply_pct / 100.0,
                reply_to_deal_rate=in_r2d_pct / 100.0,
            )
            st.success("Funnel assumptions saved.")
            st.rerun()

    st.caption(
        f"Active rates: Avg Deal **${m['eff_avg_deal']:,.0f}** ({m['avg_deal_source']}) · "
        f"Positive reply **{m['eff_reply_rate']*100:.1f}%** ({m['reply_rate_source']}) · "
        f"Positive-to-deal **{m['eff_reply_to_deal_rate']*100:.1f}%** ({m['reply_to_deal_source']})"
    )

# Shared funnel formula + example shown in BOTH views.
st.caption(f"**{m['funnel_formula_plain']}**")
st.caption(f"Example: {m['funnel_example']} · {m['warm_note']}")

# Collapsible Message / Outreach settings (persisted to config.yaml)
with st.expander("✉️ Message settings & safety limits", expanded=False):
    st.caption(
        "Offer phrasing and templates below are editable. They never auto-fill the "
        "Observation, Problem or Asset fields — review every message before copying. "
        "Nothing is auto-sent."
    )
    with st.form("message_settings_form"):
        st.markdown("**Offer-specific default phrasing**")
        edit_problems = {}
        edit_assets = {}
        for offer in VALID_OFFER_TYPES:
            p_key = f"ms_prob_{offer.replace(' ', '_')}"
            a_key = f"ms_asset_{offer.replace(' ', '_')}"
            edit_problems[offer] = st.text_input(
                f"{offer} · problem/opportunity",
                value=str(
                    (outreach_cfg.get("offer_problems") or {}).get(offer)
                    or DEFAULT_OFFER_PROBLEMS.get(offer, "")
                ),
                key=p_key,
            )
            edit_assets[offer] = st.text_input(
                f"{offer} · free asset",
                value=str(
                    (outreach_cfg.get("offer_assets") or {}).get(offer)
                    or DEFAULT_OFFER_ASSETS.get(offer, "")
                ),
                key=a_key,
            )

        st.markdown("**Platform templates**")
        st.caption(
            "Available fields: {name}, {observation}, {problem}, {sample_sentence}, "
            "{guarantee} (and {new_value} for follow-up). The sample sentence is never "
            "constructed from private research notes."
        )
        edit_templates = {}
        for tkey in ("X", "YouTube", "followup"):
            edit_templates[tkey] = st.text_area(
                f"{tkey} template",
                value=str(msg_templates.get(tkey) or DEFAULT_TEMPLATES[tkey]),
                height=70,
                key=f"ms_tpl_{tkey}",
            )

        st.markdown("**Outreach safety**")
        ms1, ms2 = st.columns(2)
        edit_followup_days = ms1.number_input(
            "Follow-up after (days)", min_value=4, max_value=7, step=1,
            value=followup_days,
        )
        edit_soft_cap = ms2.number_input(
            "Soft cap: new X DMs/day", min_value=1, max_value=200, step=1,
            value=x_dm_soft_cap,
        )
        edit_followup_value = st.text_input(
            "Default follow-up new value",
            value=str((outreach_cfg.get("followup_values") or {}).get("default") or DEFAULT_FOLLOWUP_VALUE),
        )

        ms_save = st.form_submit_button("💾 Save message settings", type="primary")
        ms_reset = st.form_submit_button("↩️ Reset to defaults")
        if ms_save:
            save_outreach_settings(
                {
                    "followup_days": int(edit_followup_days),
                    "daily_x_dm_soft_cap": int(edit_soft_cap),
                    "offer_problems": edit_problems,
                    "offer_assets": edit_assets,
                    "followup_values": {"default": edit_followup_value},
                    "templates": edit_templates,
                }
            )
            st.success("Message settings saved.")
            st.rerun()
        if ms_reset:
            reset_outreach_settings()
            st.success("Message settings reset to safe defaults.")
            st.rerun()

if m["is_getting_started"]:
    st.info(
        f"👋 **Getting started** ({m['days_of_data']} day(s) of data): "
        f"Goal is **${m['goal_amount']:,.0f}** by **{m['deadline']}**. "
        f"Log outreach and payments to build your pace trend."
    )
elif m["is_behind_warning"]:
    st.error(
        f"⚠️ **Behind Pace Warning:** You are **{abs(m['pace_diff_pct']):.1f}% behind** "
        f"the straight-line schedule (${m['cash_earned']:,.0f} earned vs. "
        f"${m['expected_by_now']:,.0f} expected by today)."
    )

# ==============================================================================
# MODE 1: COMPACT GOAL STRIP vs MODE 2: FULL REVENUE STUDIO
# ==============================================================================
if studio_mode.startswith("⚡"):
    st.markdown(
        f"""
        <div class="goal-strip">
            <div class="gs-left">
                <div class="gs-cash">${m['cash_earned']:,.0f}</div>
                <div class="gs-goal">/ ${m['goal_amount']:,.0f} ({m['pct_complete']:.1f}%)</div>
            </div>
            <div class="gs-meta">
                Remaining: ${m['remaining']:,.0f} · Pipeline: ${m['open_pipeline_value']:,.0f} ·
                Target: {m['contacts_needed_per_week']:.1f} leads/wk ({m['contacted_this_week']} sent this week)
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    daily_target = max(0.1, m["daily_outreach_target"])
    today_pct = min(1.0, m["contacted_today"] / daily_target)
    st.markdown(
        f"**Contacted today:** {m['contacted_today']} / {m['daily_outreach_target']:.1f} daily target "
        f"({m['contacts_needed_per_week']:.1f} ÷ 5 working days)"
    )
    st.progress(today_pct)
    st.caption(
        f"Formula: {m['outreach_formula_caption']} · "
        f"Positive reply {m['eff_reply_rate']*100:.0f}% ({m['reply_rate_source']}) · "
        f"Positive-to-deal {m['eff_reply_to_deal_rate']*100:.0f}% ({m['reply_to_deal_source']})"
    )
    st.caption(f"**{m['funnel_formula_plain']}** · Example: {m['funnel_example']}")
    st.caption(m["warm_note"])

    # Gentle spacing reminder + daily soft cap (editable in Message settings).
    x_contacted_today = sum(
        1
        for l in leads
        if str(l.get("platform") or "").lower() in ("x", "twitter")
        and _parse_date_safe(l.get("date_contacted")) == dt.date.today()
    )
    st.caption(
        f"🛡️ Spacing reminder: keep it human — aim for at most **{x_dm_soft_cap} new X DMs/day** "
        f"(today: {x_contacted_today}). Space sends out; never bulk-send."
    )

    # Daily Outreach warm-up queue: X leads that still need public interactions.
    with st.expander(f"🔥 X Warm-up queue", expanded=False):
        x_leads = [l for l in leads if str(l.get("platform") or "").lower() in ("x", "twitter")]
        cold_x = [l for l in x_leads if not is_x_warm(l)[0] and l.get("status") in ("new", "contacted")]
        if not cold_x:
            st.success("No X leads waiting on warm-up.")
        else:
            st.caption("Warm up with public replies before the first DM. Open a lead to log interactions.")
            for wl in cold_x[:25]:
                is_warm, inter, days = is_x_warm(wl)
                st.markdown(
                    f"- **{html.escape(str(wl['name_handle']))}** — {inter} interactions over {days} day(s) · "
                    f"{'Warm' if is_warm else 'Cold - warm up first'}"
                )
else:
    col_hero_l, col_hero_r = st.columns([1.55, 1], gap="medium")

    with col_hero_l:
        pace_cls = "pace-up" if m["pace_diff"] >= 0 else "pace-down"
        pace_arrow = "▲" if m["pace_diff"] >= 0 else "▼"
        st.markdown(
            f"""
            <div class="cash-vault">
                <div class="vault-row-top">
                    <div class="vault-eyebrow">Cash Received · Target {m['deadline']}</div>
                    <div class="{pace_cls}">{pace_arrow} ${abs(m['pace_diff']):,.0f} ({m['pace_diff_pct']:+.1f}%) vs pace</div>
                </div>
                <div class="vault-cash">${m['cash_earned']:,.0f}<span>/ ${m['goal_amount']:,.0f}</span></div>
                <div class="vault-track">
                    <div class="vault-fill" style="width: {min(100.0, m['pct_complete']):.1f}%;"></div>
                </div>
                <div class="vault-meta-grid">
                    <div><div class="vm-lbl">Remaining</div><div class="vm-val">${m['remaining']:,.0f}</div></div>
                    <div><div class="vm-lbl">Pipeline Value</div><div class="vm-val">${m['open_pipeline_value']:,.0f}</div></div>
                    <div><div class="vm-lbl">Time Left</div><div class="vm-val">{m['days_remaining']} days</div></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        k1, k2 = st.columns(2)
        with k1:
            st.markdown(
                f"""
                <div class="bento">
                    <div class="bento-top"><span class="bento-lbl">Required Pace</span><span class="bento-dot {m['pace_color']}"></span></div>
                    <div class="bento-val">${m['req_monthly']:,.0f}<span style="font-size:0.8rem;color:rgba(255,255,255,0.45)">/mo</span></div>
                    <div class="bento-sub">${m['req_weekly']:,.0f}/week needed</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                f"""
                <div class="bento">
                    <div class="bento-top"><span class="bento-lbl">Outreach Target</span><span class="bento-dot {m['outreach_color']}"></span></div>
                    <div class="bento-val">{m['contacts_needed_per_week']:.1f}<span style="font-size:0.8rem;color:rgba(255,255,255,0.45)"> /wk</span></div>
                    <div class="bento-sub">{m['contacted_this_week']} sent this week · {m['reply_rate_source']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown("<div style='height:0.55rem'></div>", unsafe_allow_html=True)
        k3, k4 = st.columns(2)
        with k3:
            st.markdown(
                f"""
                <div class="bento">
                    <div class="bento-top"><span class="bento-lbl">Pace Forecast</span><span class="bento-dot {m['forecast_color']}"></span></div>
                    <div class="bento-val">${m['projected_total_at_pace']:,.0f}</div>
                    <div class="bento-sub">Projected by {m['deadline']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                f"""
                <div class="bento">
                    <div class="bento-top"><span class="bento-lbl">Weighted Pipeline</span><span class="bento-dot {m['pipeline_color']}"></span></div>
                    <div class="bento-val">${m['projected_pipeline_rev']:,.0f}</div>
                    <div class="bento-sub">Negotiating × {m['eff_win_rate']*100:.2f}% conv ({m['reply_to_deal_source']})</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.caption(f"Formula: {m['outreach_formula_caption']}")

    with col_hero_r:
        fig_ring = go.Figure(
            go.Pie(
                values=[max(0.01, m["cash_earned"]), max(0.0, m["remaining"])],
                hole=0.77,
                sort=False,
                direction="clockwise",
                textinfo="none",
                hoverinfo="skip",
                marker=dict(colors=["#00D632", "rgba(255,255,255,0.08)"], line=dict(width=0)),
            )
        )
        fig_ring.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
            height=215,
            margin=dict(l=6, r=6, t=6, b=6),
            annotations=[
                dict(
                    text=f"<b>{m['pct_complete']:.1f}%</b><br><span style='font-size:10px;color:#888888;letter-spacing:1.5px'>OF $14K GOAL</span>",
                    x=0.5,
                    y=0.5,
                    font=dict(size=24, color="#FFFFFF", family="Clash Display, Satoshi, sans-serif"),
                    showarrow=False,
                )
            ],
        )
        st.plotly_chart(fig_ring, use_container_width=True)

        ms_html = '<div class="ms-grid">'
        for ms in m["milestones"]:
            label = f"${ms['target']:,.0f}"
            if ms["reached"]:
                ms_html += (
                    f'<div class="ms-pill done"><div class="ms-amt">✓ {label}</div>'
                    f'<div class="ms-date">{ms["date_reached"]}</div></div>'
                )
            else:
                ms_html += (
                    f'<div class="ms-pill"><div class="ms-amt">{label}</div>'
                    f'<div class="ms-locked">Locked</div></div>'
                )
        ms_html += "</div>"
        st.markdown(ms_html, unsafe_allow_html=True)

    col_vel, col_off = st.columns([1.2, 1], gap="medium")

    with col_vel:
        st.markdown('<div class="sec-title">Cash Velocity</div>', unsafe_allow_html=True)
        monthly_df = compute_monthly_revenue(leads)
        if not monthly_df.empty:
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=monthly_df["Month"],
                    y=monthly_df["Revenue"],
                    mode="lines+markers",
                    name="Cash Received",
                    line=dict(color="#00D632", width=3, shape="spline"),
                    marker=dict(size=8, color="#00D632", line=dict(width=2, color="#000000")),
                    fill="tozeroy",
                    fillcolor="rgba(0, 214, 50, 0.14)",
                )
            )
            fig.add_hline(
                y=m["req_monthly"],
                line_dash="dot",
                line_color="#FF1A1A",
                annotation_text=f"Target ${m['req_monthly']:,.0f}/mo",
                annotation_position="top left",
                annotation_font_color="#FF1A1A",
            )
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(13,13,13,0.75)",
                font=dict(color="#E5E7EB", family="Satoshi, -apple-system, sans-serif"),
                height=265,
                margin=dict(l=8, r=8, t=18, b=8),
                yaxis_title="USD ($)",
                xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
                yaxis=dict(gridcolor="rgba(255,255,255,0.06)"),
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Record a payment to see your monthly cash velocity curve.")

    with col_off:
        st.markdown('<div class="sec-title">Revenue by Offer</div>', unsafe_allow_html=True)
        offer_df = compute_offer_breakdown(
            leads,
            remaining_goal=m["remaining"],
            default_avg_deal=m["eff_avg_deal"],
        )
        max_offer_rev = max(1.0, float(offer_df["Revenue ($)"].max())) if not offer_df.empty else 1.0

        for row_start in range(0, len(offer_df), 2):
            oc1, oc2 = st.columns(2)
            for col, idx in zip((oc1, oc2), (row_start, row_start + 1)):
                if idx < len(offer_df):
                    orow = offer_df.iloc[idx]
                    pct_bar = min(100.0, float(orow["Revenue ($)"]) / max_offer_rev * 100.0)
                    col.markdown(
                        f"""
                        <div class="offer-card">
                            <div class="offer-top">
                                <span>{html.escape(str(orow['Offer Type']))}</span>
                                <span class="offer-won">{int(orow['Clients Won'])} won</span>
                            </div>
                            <div class="offer-money">${float(orow['Revenue ($)']):,.0f}</div>
                            <div class="offer-detail">{html.escape(str(orow['Avg Deal Label']))} · {int(orow['Clients Needed to Goal'])} deals to goal</div>
                            <div class="offer-track"><div class="offer-fill" style="width:{pct_bar:.1f}%"></div></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        if not offer_df.empty and offer_df["Revenue ($)"].sum() > 0:
            top_rev_row = offer_df.loc[offer_df["Revenue ($)"].idxmax()]
            top_deal_row = offer_df.loc[offer_df["Avg Deal ($)"].idxmax()]
            st.caption(
                f"🏆 Top Revenue: **{top_rev_row['Offer Type']}** (${top_rev_row['Revenue ($)']:,.0f}) · "
                f"💎 Highest Avg Deal: **{top_deal_row['Offer Type']}** (${top_deal_row['Avg Deal ($)']:,.0f})"
            )

# ==============================================================================
# STUDIO WORKSPACE (CLICK-TO-INSPECT + QUICK ACTIONS + SEGMENTED TABS)
# ==============================================================================
tab_leads, tab_pipeline, tab_followup, tab_stats, tab_perf, tab_add = st.tabs(
    [
        "Leads",
        "Pipeline",
        "Follow-up Today",
        "Stats",
        "Performance",
        "+ Add Lead",
    ]
)

with tab_leads:
    df_all = pd.DataFrame(leads) if leads else pd.DataFrame()
    if df_all.empty:
        st.write("No leads yet.")
    else:
        fc1, fc2, fc3, fc4, fc5, fc6 = st.columns([1, 1, 1, 1, 1.3, 1.1])
        platforms = ["All"] + sorted(df_all["platform"].dropna().unique().tolist())
        sel_platform = fc1.selectbox("Platform", platforms)

        statuses = ["All"] + list(VALID_STATUSES)
        sel_status = fc2.selectbox("Status", statuses)

        min_score = fc3.slider("Min Score", 1, 10, 1)
        niches = ["All"] + sorted(
            [n for n in df_all["niche"].dropna().unique().tolist() if str(n).strip()]
        )
        sel_niche = fc4.selectbox("Niche", niches)
        sort_by = fc5.selectbox(
            "Sort by",
            ["Score (high → low)", "Date added (newest)", "Date added (oldest)"],
            index=0,
        )
        hot_only = fc6.checkbox("🔥 Hot Leads Only", value=False)
        search_q = st.text_input("Search", placeholder="Search handle, notes, or query...", label_visibility="collapsed")

        filtered_df = df_all.copy()
        if sel_platform != "All":
            filtered_df = filtered_df[filtered_df["platform"] == sel_platform]
        if sel_status != "All":
            filtered_df = filtered_df[filtered_df["status"] == sel_status]
        filtered_df = filtered_df[filtered_df["score"].fillna(0) >= min_score]
        if sel_niche != "All":
            filtered_df = filtered_df[filtered_df["niche"] == sel_niche]
        if hot_only:
            hot_ids = {l["id"] for l in leads if is_hot_lead(l)}
            filtered_df = filtered_df[filtered_df["id"].isin(hot_ids)]
        if search_q.strip():
            q = search_q.strip().lower()
            mask = (
                filtered_df["name_handle"].fillna("").str.lower().str.contains(q)
                | filtered_df["notes"].fillna("").str.lower().str.contains(q)
                | filtered_df["source_query"].fillna("").str.lower().str.contains(q)
            )
            filtered_df = filtered_df[mask]

        if sort_by == "Date added (newest)":
            filtered_df = filtered_df.sort_values(["date_found", "id"], ascending=[False, False])
        elif sort_by == "Date added (oldest)":
            filtered_df = filtered_df.sort_values(["date_found", "id"], ascending=[True, True])
        else:
            filtered_df = filtered_df.sort_values(
                ["score", "likely_budget_400_plus", "date_found"], ascending=[False, False, False]
            )

        filtered_df = filtered_df.reset_index(drop=True)
        master_col, inspector_col = st.columns([1.35, 1], gap="medium")

        selected_row_pos = 0
        with master_col:
            st.caption("Click any row below to inspect & edit it on the right (scrolls horizontally if needed):")
            display_cols = [
                "id",
                "name_handle",
                "score",
                "status",
                "deal_value",
                "amount_paid",
                "platform",
                "date_found",
            ]
            event = st.dataframe(
                filtered_df[display_cols],
                use_container_width=True,
                hide_index=True,
                height=440,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "id": st.column_config.NumberColumn("ID", width="small"),
                    "name_handle": st.column_config.TextColumn("Lead", width="medium"),
                    "score": st.column_config.NumberColumn("Score", width="small"),
                    "status": st.column_config.TextColumn("Status", width="small"),
                    "deal_value": st.column_config.NumberColumn("Deal ($)", format="$%d", width="small"),
                    "amount_paid": st.column_config.NumberColumn("Paid ($)", format="$%d", width="small"),
                    "platform": st.column_config.TextColumn("Platform", width="small"),
                    "date_found": st.column_config.TextColumn("Added", width="small"),
                },
            )
            if event and event.selection and event.selection.rows:
                selected_row_pos = event.selection.rows[0]

        with inspector_col:
            if not filtered_df.empty:
                sel_id = int(filtered_df.iloc[selected_row_pos]["id"])
                lead_row = next(l for l in leads if l["id"] == sel_id)

                with st.container(border=True):
                    st.markdown(f"#### 🎛️ #{sel_id} · {lead_row['name_handle']}")
                    budget_tag = "$400+ likely" if lead_row.get("likely_budget_400_plus") else "<$400"
                    st.caption(
                        f"{lead_row['platform']} · {lead_row.get('client_type', 'other')} · "
                        f"{lead_row.get('size_tier', 'sweet_spot')} · Fit: **{lead_row.get('persona_fit', 'ok')}** · "
                        f"Score **{lead_row['score']}/10** · {budget_tag} ({lead_row.get('budget_estimate', 'medium')})"
                    )
                    st.markdown(f"**Link:** [{lead_row['link']}]({lead_row['link']})")
                    with st.expander("Research notes (private, never sent)", expanded=False):
                        _research = research_notes_from_lead(lead_row)
                        if _research:
                            for _label, _text in _research:
                                st.caption(f"**{_label}:** {_text}")
                        else:
                            st.caption("No research notes stored for this lead.")

                    # ---- O.P.A.G.E. first-message builder ----
                    today_date = dt.date.today()
                    today_iso = today_date.isoformat()
                    follow_due_iso = (today_date + dt.timedelta(days=followup_days)).isoformat()

                    is_x_lead = str(lead_row.get("platform") or "").lower() in ("x", "twitter")
                    sugg = suggestions_from_lead(lead_row, outreach_cfg)

                    skeys = {
                        "observation": f"obs_{sel_id}",
                        "problem": f"prob_{sel_id}",
                        "asset": f"asset_{sel_id}",
                        "guarantee_type": f"gt_{sel_id}",
                        "guarantee_days": f"gd_{sel_id}",
                        "guarantee_discount_pct": f"gdisc_{sel_id}",
                        "guarantee_revisions": f"gr_{sel_id}",
                        "custom_guarantee": f"gcust_{sel_id}",
                        "followup_new_value": f"fnv_{sel_id}",
                    }
                    # O/P/A never inherit private research fields. Only a previously
                    # saved, valid value is restored; research text was cleaned above.
                    _saved_obs = str(lead_row.get("observation_text") or "").strip()
                    if _saved_obs and validate_observation(_saved_obs, lead_row["name_handle"]):
                        _saved_obs = ""
                    _saved_asset = str(lead_row.get("asset_text") or "").strip()
                    if _saved_asset and validate_noun_phrase(_saved_asset):
                        _saved_asset = ""
                    _init_state(skeys["observation"], _saved_obs or sugg["observation"])
                    _init_state(skeys["problem"], str(lead_row.get("problem_text") or "").strip() or sugg["problem"])
                    _init_state(skeys["asset"], _saved_asset or sugg["asset"])
                    _init_state(skeys["guarantee_type"], lead_row.get("guarantee_type") or "pay_after_approval")
                    _init_state(skeys["guarantee_days"], int(lead_row.get("guarantee_days") or 5))
                    _init_state(skeys["guarantee_discount_pct"], int(lead_row.get("guarantee_discount_pct") or 20))
                    _init_state(skeys["guarantee_revisions"], int(lead_row.get("guarantee_revisions") or 3))
                    _init_state(skeys["custom_guarantee"], lead_row.get("custom_guarantee_text") or "")
                    _init_state(skeys["followup_new_value"], lead_row.get("followup_new_value") or sugg["followup_new_value"])

                    st.markdown("**O.P.A.G.E. first message**")
                    st.caption(
                        "All three fields start empty. Write them from their content, not from "
                        "the private research notes above."
                    )
                    st.markdown(WATCH_LABEL)
                    observation = st.text_area(
                        "O · Observation (specific, from their post)",
                        key=skeys["observation"], height=120,
                        placeholder=OBSERVATION_PLACEHOLDER,
                    )
                    problem = st.text_area(
                        "P · Problem / opportunity",
                        key=skeys["problem"], height=100,
                        placeholder=PROBLEM_PLACEHOLDER,
                    )
                    asset = st.text_area(
                        "A · Free asset (noun phrase, one, matched)",
                        key=skeys["asset"], height=100,
                        placeholder=ASSET_PLACEHOLDER,
                    )

                    watched = st.checkbox("I watched or read this content", key=f"watched_{sel_id}", value=False)
                    sample_made = st.checkbox("Sample already made", key=f"samplemade_{sel_id}", value=False)
                    asset_matches = st.checkbox("Asset matches my observation", key=f"assetmatch_{sel_id}", value=False)

                    obs_reasons = validate_observation(observation, lead_row["name_handle"])
                    for reason in obs_reasons:
                        st.error(reason)
                    asset_reason = validate_noun_phrase(asset)
                    if asset_reason:
                        st.error(asset_reason)

                    gt = st.selectbox(
                        "G · Guarantee",
                        GUARANTEE_TYPES,
                        format_func=lambda x: GUARANTEE_LABELS[x],
                        key=skeys["guarantee_type"],
                    )
                    gd = int(st.session_state[skeys["guarantee_days"]])
                    gdisc = int(st.session_state[skeys["guarantee_discount_pct"]])
                    gr = int(st.session_state[skeys["guarantee_revisions"]])
                    if gt == "delivery_time":
                        gp1, gp2 = st.columns(2)
                        gd = gp1.number_input(
                            "Delivery days (N)", min_value=1, max_value=90, step=1,
                            key=skeys["guarantee_days"],
                        )
                        gdisc = gp2.number_input(
                            "Late discount % (X)", min_value=1, max_value=100, step=1,
                            key=skeys["guarantee_discount_pct"],
                        )
                    elif gt == "revision_cap":
                        gr = st.number_input(
                            "Revision rounds (N)", min_value=1, max_value=20, step=1,
                            key=skeys["guarantee_revisions"],
                        )
                    gcust = st.text_input(
                        "Custom guarantee (optional, overrides dropdown)",
                        key=skeys["custom_guarantee"],
                    )
                    st.caption(GUARANTEE_NOTE)
                    if has_outcome_guarantee(gcust):
                        st.error(OUTCOME_WARNING)

                    followup_value = st.text_input(
                        "Follow-up new value (noun phrase)",
                        key=skeys["followup_new_value"],
                        placeholder=FOLLOWUP_PLACEHOLDER,
                    )
                    fu_reason = validate_noun_phrase(followup_value, FOLLOWUP_NOUN_HINT)
                    if fu_reason:
                        st.error(fu_reason)

                    guarantee_line = format_guarantee(gt, gd, gdisc, gr, gcust)
                    message = build_opage_message(
                        platform=lead_row["platform"],
                        name_handle=lead_row["name_handle"],
                        observation=observation,
                        problem=problem,
                        asset=asset,
                        guarantee_type=gt,
                        guarantee_days=gd,
                        guarantee_discount_pct=gdisc,
                        guarantee_revisions=gr,
                        custom_guarantee=gcust,
                        sample_already_made=sample_made,
                        templates=msg_templates,
                    )
                    wc, wc_status = word_count_info(message)
                    warnings = message_warnings(message, lead_row["platform"], gcust)
                    if wc > 70:
                        _hint = longest_field_hint(
                            observation,
                            problem,
                            ("I made " if sample_made else "I can put together ") + (asset or "") + " as a free sample",
                            guarantee_line,
                        )
                        if _hint:
                            st.caption(_hint)

                    checklist = copy_checklist(
                        observation=observation,
                        name_handle=lead_row["name_handle"],
                        guarantee=guarantee_line,
                        message=message,
                        platform=lead_row["platform"],
                        custom_guarantee=gcust,
                    )
                    checklist.insert(
                        1,
                        {"label": "Asset matches my observation", "ok": bool(asset_matches)},
                    )
                    can_copy = (
                        watched
                        and not obs_reasons
                        and not asset_reason
                        and all(item["ok"] for item in checklist)
                    )
                    st.markdown("**Checklist before copying**")
                    for item in checklist:
                        st.caption(("✅ " if item["ok"] else "⬜ ") + item["label"])

                    wc_color = {"green": "#00D632", "amber": "#F59E0B", "red": "#FF1A1A"}[wc_status]
                    st.markdown(
                        f'<div style="display:flex;justify-content:space-between;align-items:center;margin:0.4rem 0;">'
                        f'<span style="font-size:0.72rem;color:rgba(255,255,255,0.6);">Full message (scroll if long)</span>'
                        f'<span style="font-family:JetBrains Mono, monospace;font-size:0.72rem;font-weight:700;color:{wc_color};">{wc} words · {wc_status} · {LENGTH_HINT}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    st.markdown(
                        f'<div class="opener-wrap" style="max-height:260px;overflow-y:auto;">{html.escape(message)}</div>',
                        unsafe_allow_html=True,
                    )
                    for w in warnings:
                        st.warning(w)
                    if not can_copy:
                        if not observation.strip() or obs_reasons:
                            st.warning("Add a specific observation before copying.")
                        elif not watched:
                            st.warning("Tick 'I watched or read this content' before copying.")
                        else:
                            st.warning("Fix the unchecked items in the checklist before copying.")

                    # Optional AI polish — only when a key is already configured.
                    polished = st.session_state.get(f"polished_{sel_id}")
                    if has_llm_key():
                        if st.button("✨ Polish wording", key=f"pol_{sel_id}", use_container_width=True):
                            polished_new, ok = polish_wording(message, guarantee_line)
                            if ok:
                                st.session_state[f"polished_{sel_id}"] = polished_new
                                st.success("Polished (guarantee unchanged).")
                                st.rerun()
                            else:
                                st.warning("Polish unavailable or it would change the guarantee — original kept.")
                        if polished:
                            c_or, c_po = st.columns(2)
                            with c_or:
                                st.markdown("**Original**")
                                st.markdown(
                                    f'<div class="opener-wrap" style="max-height:220px;overflow-y:auto;">{html.escape(message)}</div>',
                                    unsafe_allow_html=True,
                                )
                            with c_po:
                                st.markdown("**Polished**")
                                st.markdown(
                                    f'<div class="opener-wrap" style="max-height:220px;overflow-y:auto;">{html.escape(polished)}</div>',
                                    unsafe_allow_html=True,
                                )
                            use_polished = st.checkbox("Use polished wording when copying", key=f"usepol_{sel_id}", value=False)
                        else:
                            use_polished = False
                    else:
                        use_polished = False

                    final_msg = polished if (use_polished and polished) else message
                    final_wc = word_count_info(final_msg)[0]

                    def _save_message_fields():
                        update_lead(
                            DB_PATH,
                            sel_id,
                            {
                                "observation_text": st.session_state[skeys["observation"]],
                                "problem_text": st.session_state[skeys["problem"]],
                                "asset_text": st.session_state[skeys["asset"]],
                                "custom_guarantee_text": st.session_state[skeys["custom_guarantee"]],
                                "guarantee_type": st.session_state[skeys["guarantee_type"]],
                                "guarantee_days": st.session_state[skeys["guarantee_days"]],
                                "guarantee_discount_pct": st.session_state[skeys["guarantee_discount_pct"]],
                                "guarantee_revisions": st.session_state[skeys["guarantee_revisions"]],
                                "followup_new_value": st.session_state[skeys["followup_new_value"]],
                                "message_word_count": final_wc,
                            },
                        )
                        export_csv(DB_PATH, CSV_PATH)

                    cb1, cb2 = st.columns(2)
                    if cb1.button("📋 Copy message", key=f"cm_{sel_id}", disabled=not can_copy, use_container_width=True):
                        st.session_state["pending_copy_text"] = final_msg
                        st.session_state["pending_copy_msg"] = "Copied"
                        st.rerun()
                    if cb2.button("📋 Copy and mark contacted", key=f"cmc_{sel_id}", type="primary", disabled=not can_copy, use_container_width=True):
                        _save_message_fields()
                        update_lead(
                            DB_PATH,
                            sel_id,
                            {
                                "status": "contacted",
                                "date_contacted": lead_row.get("date_contacted") or today_iso,
                                "follow_up_date": lead_row.get("follow_up_date") or follow_due_iso,
                            },
                        )
                        export_csv(DB_PATH, CSV_PATH)
                        st.session_state["pending_copy_text"] = final_msg
                        st.session_state["pending_copy_msg"] = f"Copied and marked #{sel_id} contacted (follow-up {follow_due_iso})."
                        st.rerun()

                    if st.session_state.get("pending_copy_msg"):
                        st.success(st.session_state.pop("pending_copy_msg"))
                        pending_txt = json.dumps(st.session_state.pop("pending_copy_text", ""))
                        components.html(
                            f"<script>if (navigator.clipboard) {{ navigator.clipboard.writeText({pending_txt}).catch(() => {{}}); }}</script>",
                            height=0,
                        )

                    if st.button("💾 Save message inputs", key=f"svmsg_{sel_id}", use_container_width=True):
                        _save_message_fields()
                        st.success("Message inputs saved.")
                        st.rerun()

                    # ---- X warm-up tracker ----
                    if is_x_lead:
                        st.markdown("#### 🔥 X Warm-up Tracker")
                        is_warm, inter_count, days_elapsed = is_x_warm(lead_row)
                        st.markdown(
                            f"**Warm-up: {inter_count} public replies** · "
                            + ("Warm" if is_warm else "Cold - warm up first")
                        )
                        if not is_warm:
                            st.warning("This lead hasn't seen you yet. Warm-up replies usually lift replies a lot.")
                        if st.button("＋ Add warm-up reply", key=f"wua_{sel_id}", use_container_width=True):
                            update_lead(
                                DB_PATH,
                                sel_id,
                                {
                                    "warmup_replies_count": int(lead_row.get("warmup_replies_count") or 0) + 1,
                                    "warmup_started_at": lead_row.get("warmup_started_at") or today_iso,
                                    "last_warmup_at": dt.datetime.now().isoformat(timespec="seconds"),
                                },
                            )
                            st.rerun()

                        def _flag_changed(field, skey):
                            update_lead(
                                DB_PATH,
                                sel_id,
                                {
                                    field: 1 if st.session_state[skey] else 0,
                                    "warmup_started_at": lead_row.get("warmup_started_at") or today_iso,
                                    "last_warmup_at": dt.datetime.now().isoformat(timespec="seconds"),
                                },
                            )

                        wu1, wu2, wu3 = st.columns(3)
                        wu1.checkbox(
                            "👍 Liked", value=bool(lead_row.get("warmup_liked")),
                            key=f"wul_{sel_id}", on_change=_flag_changed,
                            args=("warmup_liked", f"wul_{sel_id}"),
                        )
                        wu2.checkbox(
                            "💬 Replied", value=bool(lead_row.get("warmup_replied")),
                            key=f"wur_{sel_id}", on_change=_flag_changed,
                            args=("warmup_replied", f"wur_{sel_id}"),
                        )
                        wu3.checkbox(
                            "🔁 Quote-posted", value=bool(lead_row.get("warmup_quote_posted")),
                            key=f"wuq_{sel_id}", on_change=_flag_changed,
                            args=("warmup_quote_posted", f"wuq_{sel_id}"),
                        )

                    # ---- Reply quality buttons ----
                    st.markdown("**Mark reply**")
                    reply_btns = [
                        ("😊 Interested", "replied - interested"),
                        ("⏳ Not now", "replied - not now"),
                        ("🚫 No thanks", "replied - no thanks"),
                        ("❓ Question", "replied - question"),
                    ]
                    rb_cols = st.columns(4)
                    for col, (label, status_val) in zip(rb_cols, reply_btns):
                        if col.button(
                            label,
                            key=f"rep_{status_val.replace(' ', '_')}_{sel_id}",
                            use_container_width=True,
                        ):
                            update_lead(
                                DB_PATH,
                                sel_id,
                                {"status": status_val, "date_contacted": lead_row.get("date_contacted") or today_iso},
                            )
                            export_csv(DB_PATH, CSV_PATH)
                            st.rerun()

                    with st.form(f"edit_lead_{sel_id}"):
                        e1, e2 = st.columns(2)
                        new_status = e1.selectbox(
                            "Status",
                            VALID_STATUSES,
                            index=VALID_STATUSES.index(lead_row["status"])
                            if lead_row["status"] in VALID_STATUSES
                            else 0,
                        )
                        cur_offer = lead_row.get("offer_type") or "other"
                        new_offer = e2.selectbox(
                            "Offer Type",
                            VALID_OFFER_TYPES,
                            index=VALID_OFFER_TYPES.index(cur_offer)
                            if cur_offer in VALID_OFFER_TYPES
                            else 3,
                        )

                        e3, e4 = st.columns(2)
                        new_deal = e3.number_input("Deal ($)", min_value=0.0, step=50.0, value=float(lead_row.get("deal_value") or 0.0))
                        new_paid = e4.number_input("Paid ($)", min_value=0.0, step=50.0, value=float(lead_row.get("amount_paid") or 0.0))

                        e5, e6 = st.columns(2)
                        new_contacted = e5.date_input("Contacted", value=_parse_date_safe(lead_row.get("date_contacted")))
                        new_follow = e6.date_input("Follow-up", value=_parse_date_safe(lead_row.get("follow_up_date")))

                        new_pay_date = st.date_input("Payment Date", value=_parse_date_safe(lead_row.get("payment_date")))
                        new_notes = st.text_area("Notes", value=lead_row.get("notes") or "", height=68)

                        s_col, d_col = st.columns([2.5, 1])
                        save_clicked = s_col.form_submit_button("💾 Save", type="primary", use_container_width=True)
                        del_clicked = d_col.form_submit_button("🗑️", use_container_width=True)

                        if save_clicked:
                            contacted_str = new_contacted.isoformat() if new_contacted else (today_iso if new_status != "new" else None)
                            pay_str = new_pay_date.isoformat() if new_pay_date else (today_iso if new_paid > 0 else None)
                            update_lead(
                                DB_PATH,
                                sel_id,
                                {
                                    "status": new_status,
                                    "offer_type": new_offer,
                                    "deal_value": new_deal,
                                    "amount_paid": new_paid,
                                    "date_contacted": contacted_str,
                                    "follow_up_date": new_follow.isoformat() if new_follow else None,
                                    "payment_date": pay_str,
                                    "notes": new_notes,
                                },
                            )
                            export_csv(DB_PATH, CSV_PATH)
                            st.success("Saved!")
                            st.rerun()

                        if del_clicked:
                            delete_lead(DB_PATH, sel_id)
                            export_csv(DB_PATH, CSV_PATH)
                            st.warning("Deleted.")
                            st.rerun()

with tab_pipeline:
    stage_colors = {
        "new": "#38BDF8",
        "contacted": "#A78BFA",
        "replied - interested": "#00D632",
        "replied - not now": "#F59E0B",
        "replied - no thanks": "#6B7280",
        "replied - question": "#F5C518",
        "negotiating": "#FF1A1A",
        "won": "#00D632",
        "lost": "#6B7280",
        "closed - no reply": "#6B7280",
    }
    cols = st.columns(3)
    for idx, status in enumerate(VALID_STATUSES):
        stage_leads = [l for l in leads if l.get("status") == status]
        dot = stage_colors.get(status, "#9CA3AF")
        with cols[idx % 3]:
            st.markdown(
                f"#### <span style='color:{dot}'>●</span> {status.upper()} ({len(stage_leads)})",
                unsafe_allow_html=True,
            )
            if not stage_leads:
                st.caption("Empty")
            for sl in stage_leads:
                with st.container(border=True):
                    st.markdown(f"**{sl['name_handle']}** · `{sl['platform']}` · **{sl['score']}/10**")
                    st.caption(f"{sl.get('offer_type', 'other')} · Deal ${float(sl.get('deal_value') or 0):,.0f}")
                    if sl.get("notes"):
                        st.caption(sl["notes"][:120])

with tab_followup:
    today = dt.date.today()
    due_leads = []
    for l in leads:
        if l.get("status") in ("won", "lost", "negotiating", "closed - no reply"):
            continue
        if l.get("followup_sent_date"):
            continue  # exactly one follow-up per lead
        c_date = _parse_date_safe(l.get("date_contacted"))
        f_date = _parse_date_safe(l.get("follow_up_date"))
        is_due = bool(c_date and (today - c_date).days >= followup_days)
        is_due_date = bool(f_date and f_date <= today)
        if is_due or is_due_date:
            due_leads.append(l)

    st.markdown(f"**{len(due_leads)} lead(s) need a follow-up today**")
    st.caption(
        f"One value-add follow-up per lead, {followup_days} days after contact "
        "(editable in Message settings). Move on if there's no reply."
    )

    if st.session_state.get("fu_copy_msg"):
        st.success(st.session_state.pop("fu_copy_msg"))
        fu_txt = json.dumps(st.session_state.pop("fu_copy_text", ""))
        components.html(
            f"<script>if (navigator.clipboard) {{ navigator.clipboard.writeText({fu_txt}).catch(() => {{}}); }}</script>",
            height=0,
        )

    if not due_leads:
        st.success("You're all caught up on follow-ups!")
    else:
        for dl in due_leads:
            did = int(dl["id"])
            with st.container(border=True):
                st.markdown(
                    f"""
                    <div class="lead-glass">
                        <div class="lg-top">
                            <div>
                                <span class="lg-name">{html.escape(str(dl['name_handle']))}</span>
                                <span class="lg-meta">{html.escape(str(dl['platform']))} · {html.escape(str(dl['status']))}</span>
                            </div>
                            <div class="lg-badge">Due: {html.escape(str(dl.get('follow_up_date') or 'contacted'))}</div>
                        </div>
                        <div class="lg-reason">{html.escape(str(dl.get('notes') or ''))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown(f"[Open Profile / Post]({dl['link']})")

                fk = f"fu_val_{did}"
                _init_state(fk, dl.get("followup_new_value") or "")
                new_value = st.text_input(
                    "New value to add (noun phrase, required)",
                    key=fk,
                    placeholder=FOLLOWUP_PLACEHOLDER,
                )
                fu_reason = validate_noun_phrase(new_value, FOLLOWUP_NOUN_HINT)
                if fu_reason:
                    st.error(fu_reason)
                preview = build_followup_message(
                    name_handle=dl["name_handle"],
                    new_value=(new_value or "").strip() or "{new_value}",
                    templates=msg_templates,
                )
                st.markdown(
                    f'<div class="opener-wrap" style="max-height:160px;overflow-y:auto;">{html.escape(preview)}</div>',
                    unsafe_allow_html=True,
                )
                fc1, fc2 = st.columns(2)
                if fc1.button(
                    "📋 Copy follow-up & mark sent",
                    key=f"fusend_{did}",
                    type="primary",
                    disabled=(not (new_value or "").strip()) or bool(fu_reason),
                    use_container_width=True,
                ):
                    update_lead(
                        DB_PATH,
                        did,
                        {
                            "followup_new_value": new_value.strip(),
                            "followup_sent_date": today.isoformat(),
                        },
                    )
                    export_csv(DB_PATH, CSV_PATH)
                    st.session_state["fu_copy_text"] = preview
                    st.session_state["fu_copy_msg"] = f"Follow-up copied & marked sent for #{did}."
                    st.rerun()
                if fc2.button("🚫 Skip", key=f"fuskip_{did}", use_container_width=True):
                    update_lead(DB_PATH, did, {"followup_sent_date": today.isoformat()})
                    export_csv(DB_PATH, CSV_PATH)
                    st.rerun()

    # After a follow-up is sent: suggest moving on, unless they replied (override).
    sent_awaiting = [
        l
        for l in leads
        if l.get("followup_sent_date")
        and l.get("status") in ("contacted", "replied - question")
    ]
    if sent_awaiting:
        st.markdown("#### Awaiting reply after follow-up")
        st.caption("No reply? Move on — status defaults to 'closed - no reply' unless you override it.")
        for dl in sent_awaiting:
            did = int(dl["id"])
            mo1, mo2 = st.columns([2, 1])
            with mo1:
                override = st.selectbox(
                    f"Status · {dl['name_handle']}",
                    [
                        "closed - no reply",
                        "replied - interested",
                        "replied - not now",
                        "replied - no thanks",
                        "replied - question",
                        "contacted",
                    ],
                    key=f"fumove_{did}",
                )
            with mo2:
                if st.button("Move on", key=f"fumovebtn_{did}", use_container_width=True):
                    update_lead(DB_PATH, did, {"status": override})
                    export_csv(DB_PATH, CSV_PATH)
                    st.rerun()

with tab_stats:
    s1, s2, s3 = st.columns(3)
    s1.metric("Leads Found", m["n_found"])
    s2.metric("Sent / Contacted", m["n_contacted"])
    s3.metric("All Replies", m["n_replied"], f"{m['real_reply_rate']*100:.1f}% reply rate")
    p1, p2, p3 = st.columns(3)
    p1.metric(
        "Positive Replies",
        m["n_positive"],
        f"{m['real_positive_reply_rate']*100:.1f}% positive reply rate",
    )
    p2.metric("Positive → Deal", f"{m['real_reply_to_deal_rate']*100:.1f}%")
    p3.metric("Deals Won", m["n_won"], f"{m['real_win_rate']*100:.1f}% win rate")

    st.metric("Outstanding Payments (Won Deal Value − Paid)", f"${m['outstanding_payments']:,.0f}")

    if leads:
        df_wk = pd.DataFrame(leads)
        df_wk["date_dt"] = pd.to_datetime(df_wk["date_found"], errors="coerce")
        df_wk = df_wk.dropna(subset=["date_dt"])
        if not df_wk.empty:
            df_wk["week"] = df_wk["date_dt"].dt.to_period("W").apply(lambda r: r.start_time.strftime("%Y-%m-%d"))
            wk_counts = df_wk.groupby("week").size().reset_index(name="Leads Found")
            fig_wk = px.bar(wk_counts, x="week", y="Leads Found", title="Leads Found per Week", color_discrete_sequence=["#FF1A1A"])
            fig_wk.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(13,13,13,0.75)",
                font=dict(color="#E5E7EB"), height=280, margin=dict(l=10, r=10, t=40, b=10),
            )
            st.plotly_chart(fig_wk, use_container_width=True)

with tab_perf:
    if not leads:
        st.write("No data yet.")
    else:
        quality = compute_reply_quality(leads)

        def _qtable(title, key):
            st.markdown(f"#### {title}")
            frame = quality[key]
            if frame.empty:
                st.caption("No leads in this breakdown yet.")
            else:
                st.dataframe(frame, use_container_width=True, hide_index=True)

        q1, q2 = st.columns(2, gap="medium")
        with q1:
            _qtable("By Platform (sent / replies / positive)", "by_platform")
        with q2:
            _qtable("By Offer Type", "by_offer_type")

        q3, q4 = st.columns(2, gap="medium")
        with q3:
            _qtable("By Guarantee Type", "by_guarantee_type")
        with q4:
            _qtable("By Message Length Bucket", "by_length_bucket")

        _qtable("Warm vs Cold (X)", "by_warm_cold")

        st.markdown("#### 🏆 What's Working")
        if quality["whats_working"].empty:
            st.caption(
                "Hidden until a group has at least 10 sends. Log more outreach to unlock "
                "this table (sorted by positive reply rate)."
            )
        else:
            st.caption("Groups with 10+ sends, sorted by positive reply rate.")
            st.dataframe(quality["whats_working"], use_container_width=True, hide_index=True)

        # Source query (legacy view) + persona performance.
        df_p = pd.DataFrame(leads)
        df_p["source_query"] = df_p["source_query"].replace("", "(manual / unknown)")
        query_perf = (
            df_p.groupby("source_query", dropna=False)
            .agg(Leads=("id", "count"), Revenue=("amount_paid", "sum"))
            .sort_values(["Revenue", "Leads"], ascending=False)
            .reset_index()
        )
        st.markdown("#### By Source Query")
        st.dataframe(query_perf, use_container_width=True, hide_index=True)

        pp = compute_persona_performance(leads)
        pp1, pp2 = st.columns(2, gap="medium")
        with pp1:
            st.markdown("#### Persona Performance · Client Type")
            st.dataframe(pd.DataFrame(pp["by_client_type"]), use_container_width=True, hide_index=True)
        with pp2:
            st.markdown("#### Persona Performance · Size Tier")
            st.dataframe(pd.DataFrame(pp["by_size_tier"]), use_container_width=True, hide_index=True)

with tab_add:
    st.markdown("Add leads from referrals, DMs, Instagram, or anywhere outside automation:")
    with st.form("add_manual_lead"):
        a1, a2, a3 = st.columns(3)
        m_platform = a1.selectbox("Platform", ["X", "YouTube", "Instagram", "Referral", "DM", "Other"])
        m_handle = a2.text_input("Name / Handle*", placeholder="@client_handle or Name")
        m_link = a3.text_input("Profile / Post Link*", placeholder="https://...")

        a4, a5, a6 = st.columns(3)
        m_niche = a4.text_input("Niche", placeholder="SaaS, Coaching, Podcast...")
        m_offer = a5.selectbox("Offer Type", VALID_OFFER_TYPES)
        m_status = a6.selectbox("Status", VALID_STATUSES)

        a7, a8, a9 = st.columns(3)
        m_score = a7.slider("Score", 1, 10, 8)
        m_deal = a8.number_input("Deal Value ($)", min_value=0.0, step=50.0, value=0.0)
        m_paid = a9.number_input("Amount Paid ($)", min_value=0.0, step=50.0, value=0.0)

        m_opener = st.text_input("Suggested Opening Line", "")
        m_notes = st.text_area("Notes", "")

        submitted = st.form_submit_button("➕ Add Lead", type="primary", use_container_width=True)
        if submitted:
            if not m_handle.strip() or not m_link.strip():
                st.error("Name/Handle and Link are required.")
            else:
                today_str = dt.date.today().isoformat()
                row_id = insert_lead(
                    DB_PATH,
                    {
                        "date_found": today_str,
                        "platform": m_platform,
                        "name_handle": m_handle.strip(),
                        "link": m_link.strip(),
                        "niche": m_niche.strip(),
                        "score": m_score,
                        "reason": "Manually added lead",
                        "suggested_opening_line": m_opener.strip(),
                        "source_query": "manual",
                        "status": m_status,
                        "date_contacted": today_str if m_status != "new" else None,
                        "offer_type": m_offer,
                        "deal_value": m_deal,
                        "amount_paid": m_paid,
                        "payment_date": today_str if m_paid > 0 else None,
                        "notes": m_notes.strip(),
                        "is_sample": 0,
                    },
                )
                if row_id is None:
                    st.warning("A lead with that exact link already exists.")
                else:
                    export_csv(DB_PATH, CSV_PATH)
                    st.success(f"Added lead #{row_id}!")
                    st.rerun()
