# Lead Finder & $14k Revenue Tracker

Daily read-only lead discovery on **X (Twitter)** and **YouTube** + a mobile-friendly **Streamlit** CRM and revenue goal tracker for freelance video editors & motion designers.

---

## 1. Prerequisites & Installation

This project uses **[uv](https://docs.astral.sh/uv/)** and **[Agent Reach](https://github.com/Panniantong/Agent-Reach)**.

```powershell
# 1. Install Agent Reach (if not already installed)
uv tool install https://github.com/Panniantong/Agent-Reach/archive/main.zip

# 2. Add X (Twitter) channel and verify health
agent-reach add twitter
agent-reach doctor --text

# 3. Install project dependencies
cd lead-finder
uv sync
```

---

## 2. X (Twitter) Burner Account Setup

**Never use your main X account.** Create a dedicated burner X account, then run:

```powershell
agent-reach login twitter
```

This opens Agent Reach's dedicated browser window so you can sign in yourself. Cookies stay local—never commit them.

If X is not logged in or hits a rate limit, the pipeline logs a warning and continues with YouTube automatically.

---

## 3. Environment & Config

1. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
2. Add your LLM API key (`ANTHROPIC_API_KEY` by default, or set `LLM_PROVIDER=google` with `GOOGLE_API_KEY`, or `LLM_PROVIDER=openai` with `OPENAI_API_KEY`).
3. *(Optional)* Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (from `@BotFather`) to receive alerts for leads with score ≥ 7.
4. Edit `config.yaml` anytime to adjust search queries, negative terms, delays, or your `$14,000` / `2027-08-31` goal.

---

## 4. First Run & Dry-Run Test

```powershell
# Dry-run: searches, filters, and scores without saving or sending Telegram alerts
uv run python -m src.pipeline --dry-run

# Live run: saves to leads.db, exports leads.csv, backs up DB, and notifies Telegram
uv run python -m src.pipeline
```

*(Tip: pass `--no-llm` during offline tests to preview search & filtering without spending API tokens.)*

---

## 5. Launch the Dashboard

```powershell
# Optional: seed sample leads & payments to preview the goal tracker
uv run python -m src.pipeline --seed

# Launch Custom Studio UI (Apple Liquid Glass × Cash App × ARTBYJAY, port 8000)
uv run python -m web.server

# Or launch Streamlit Dashboard (port 8501)
uv run streamlit run dashboard/app.py
```

When you're ready for real data, click **Delete Sample Data** in the dashboard banner or run:
```powershell
uv run python -m src.pipeline --clear-sample
```

---

## 6. Daily Scheduling

### Windows Task Scheduler
Create a daily task running at 09:00:
- **Program:** `uv`
- **Arguments:** `run python -m src.pipeline`
- **Start in:** `C:\Users\jeje oluwayankunmi\.gemini\antigravity\scratch\lead-finder`

### Linux / macOS Cron
```cron
0 9 * * * cd /path/to/lead-finder && uv run python -m src.pipeline >> logs/daily.log 2>&1
```

### GitHub Actions
See `.github/workflows/daily-leads.yml` (add your API keys under repository **Secrets**).

---

## Hard Rules Built In
- **Read-only:** Never auto-DMs, auto-replies, follows, likes, or posts.
- **Low volume:** Random 10–18s delays between searches + persistent URL cache (`cache/seen_posts.json`).
- **Daily backups:** Automatic rolling 7-day SQLite backups in `backups/`.
