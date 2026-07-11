"""監視対象の管理と状態確認を行う簡易ダッシュボード(FastAPI)。

`python run.py web` で起動すると、バックグラウンドの監視ループも同一プロセス内で
自動的に開始される。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import MatchRule, Target, TargetStore
from .storage import StateStore
from .watcher import run_forever

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

store = TargetStore()
state_store = StateStore()
_watcher_task: asyncio.Task | None = None
_stop_event: asyncio.Event | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _watcher_task, _stop_event
    logging.basicConfig(level=logging.INFO)
    _stop_event = asyncio.Event()
    _watcher_task = asyncio.create_task(run_forever(store, state_store, _stop_event))
    logger.info("バックグラウンド監視ループを起動しました")
    try:
        yield
    finally:
        _stop_event.set()
        if _watcher_task:
            await _watcher_task


app = FastAPI(title="Ticket Watcher", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _rows_for_template() -> list[dict]:
    rows = []
    for t in store.list():
        s = state_store.get(t.id)
        rows.append({"target": t, "state": s})
    return rows


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"rows": _rows_for_template()})


@app.get("/api/targets")
async def api_targets():
    rows = _rows_for_template()
    return [
        {
            "id": r["target"].id,
            "name": r["target"].name,
            "url": r["target"].url,
            "enabled": r["target"].enabled,
            "status": r["state"].last_status,
            "last_checked_at": r["state"].last_checked_at,
            "last_status_changed_at": r["state"].last_status_changed_at,
            "last_notified_at": r["state"].last_notified_at,
            "last_error": r["state"].last_error,
        }
        for r in rows
    ]


@app.post("/targets")
async def create_target(
    name: str = Form(...),
    url: str = Form(...),
    render_js: bool = Form(False),
    check_interval_sec: int = Form(60),
    sale_start_at: str = Form(""),
    burst_window_sec: int = Form(300),
    burst_interval_sec: int = Form(5),
    notify_channels: str = Form("ntfy"),
    selector: str = Form(""),
    available_keywords: str = Form("受付中,販売中,予約受付中"),
    unavailable_keywords: str = Form("完売,販売終了,受付終了,SOLD OUT"),
):
    import uuid

    target = Target(
        id=uuid.uuid4().hex[:12],
        name=name,
        url=url,
        render_js=render_js,
        check_interval_sec=check_interval_sec,
        sale_start_at=sale_start_at or None,
        burst_window_sec=burst_window_sec,
        burst_interval_sec=burst_interval_sec,
        notify_channels=[c.strip() for c in notify_channels.split(",") if c.strip()],
        rule=MatchRule(
            selector=selector or None,
            available_if_contains=[k.strip() for k in available_keywords.split(",") if k.strip()],
            unavailable_if_contains=[k.strip() for k in unavailable_keywords.split(",") if k.strip()],
        ),
    )
    store.add(target)
    return RedirectResponse("/", status_code=303)


@app.post("/targets/{target_id}/toggle")
async def toggle_target(target_id: str):
    target = store.get(target_id)
    if not target:
        raise HTTPException(404, "target not found")
    target.enabled = not target.enabled
    store.update(target)
    return RedirectResponse("/", status_code=303)


@app.post("/targets/{target_id}/delete")
async def delete_target(target_id: str):
    store.delete(target_id)
    state_store.delete(target_id)
    return RedirectResponse("/", status_code=303)
