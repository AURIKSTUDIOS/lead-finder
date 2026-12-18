"""Lightweight Starlette + Uvicorn server for the ARTBYJAY Lead & Revenue Studio UI."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from src.analytics import (
    compute_goal_metrics,
    compute_monthly_revenue,
    compute_offer_breakdown,
    compute_persona_performance,
)
from src.config import load_config
from src.db import (
    VALID_OFFER_TYPES,
    VALID_STATUSES,
    delete_lead,
    delete_sample_leads,
    export_csv,
    init_db,
    insert_lead,
    list_leads,
    update_lead,
)
from src.seed import seed_sample_data

WEB_DIR = Path(__file__).resolve().parent


def _get_paths() -> tuple[dict[str, Any], str, str]:
    cfg = load_config()
    db_cfg = cfg["database"]
    init_db(db_cfg["path"])
    return cfg, db_cfg["path"], db_cfg["csv_export_path"]


async def index(request: Request) -> HTMLResponse:
    html_path = WEB_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


async def api_dashboard(request: Request) -> JSONResponse:
    cfg, db_path, _ = _get_paths()
    goal_cfg = cfg["goal"]
    leads = list_leads(db_path)
    metrics = compute_goal_metrics(leads, goal_cfg)
    monthly_df = compute_monthly_revenue(leads)
    offer_df = compute_offer_breakdown(
        leads,
        remaining_goal=metrics["remaining"],
        default_avg_deal=float(goal_cfg.get("defaults", {}).get("avg_deal_size", 500)),
    )

    return JSONResponse(
        {
            "metrics": metrics,
            "monthly": monthly_df.to_dict(orient="records"),
            "offers": offer_df.to_dict(orient="records"),
            "persona_performance": compute_persona_performance(leads),
            "leads": leads,
            "sample_count": sum(1 for l in leads if l.get("is_sample")),
            "statuses": list(VALID_STATUSES),
            "offer_types": list(VALID_OFFER_TYPES),
        }
    )


async def api_create_lead(request: Request) -> JSONResponse:
    _, db_path, csv_path = _get_paths()
    body = await request.json()
    handle = str(body.get("name_handle") or "").strip()
    link = str(body.get("link") or "").strip()
    if not handle or not link:
        return JSONResponse({"error": "name_handle and link are required"}, status_code=400)

    today_str = dt.date.today().isoformat()
    status = body.get("status", "new")
    amount_paid = float(body.get("amount_paid") or 0.0)
    row_id = insert_lead(
        db_path,
        {
            "date_found": today_str,
            "platform": body.get("platform", "Other"),
            "name_handle": handle,
            "link": link,
            "niche": str(body.get("niche") or "").strip(),
            "score": int(body.get("score") or 8),
            "reason": str(body.get("reason") or "Manually added lead").strip(),
            "suggested_opening_line": str(body.get("suggested_opening_line") or "").strip(),
            "source_query": "manual",
            "status": status,
            "date_contacted": today_str if status != "new" else None,
            "offer_type": body.get("offer_type", "other"),
            "deal_value": float(body.get("deal_value") or 0.0),
            "amount_paid": amount_paid,
            "payment_date": today_str if amount_paid > 0 else None,
            "notes": str(body.get("notes") or "").strip(),
            "is_sample": 0,
        },
    )
    if row_id is None:
        return JSONResponse({"error": "A lead with that link already exists"}, status_code=409)
    export_csv(db_path, csv_path)
    return JSONResponse({"id": row_id}, status_code=201)


async def api_update_lead(request: Request) -> JSONResponse:
    _, db_path, csv_path = _get_paths()
    lead_id = int(request.path_params["lead_id"])
    body = await request.json()
    update_lead(db_path, lead_id, body)
    export_csv(db_path, csv_path)
    return JSONResponse({"ok": True})


async def api_delete_lead(request: Request) -> JSONResponse:
    _, db_path, csv_path = _get_paths()
    lead_id = int(request.path_params["lead_id"])
    delete_lead(db_path, lead_id)
    export_csv(db_path, csv_path)
    return JSONResponse({"ok": True})


async def api_clear_sample(request: Request) -> JSONResponse:
    _, db_path, csv_path = _get_paths()
    deleted = delete_sample_leads(db_path)
    export_csv(db_path, csv_path)
    return JSONResponse({"deleted": deleted})


async def api_seed_sample(request: Request) -> JSONResponse:
    _, db_path, csv_path = _get_paths()
    inserted = seed_sample_data(db_path)
    export_csv(db_path, csv_path)
    return JSONResponse({"inserted": inserted})


app = Starlette(
    routes=[
        Route("/", index, methods=["GET"]),
        Route("/api/dashboard", api_dashboard, methods=["GET"]),
        Route("/api/leads", api_create_lead, methods=["POST"]),
        Route("/api/leads/{lead_id:int}", api_update_lead, methods=["PATCH"]),
        Route("/api/leads/{lead_id:int}", api_delete_lead, methods=["DELETE"]),
        Route("/api/sample/clear", api_clear_sample, methods=["POST"]),
        Route("/api/sample/seed", api_seed_sample, methods=["POST"]),
    ]
)


def main() -> None:
    uvicorn.run("web.server:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
