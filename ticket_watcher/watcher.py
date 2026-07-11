"""状態を継続的に監視し、変化を検知したら通知するメインループ。

設定ファイル(TargetStore)の変更(追加/削除/編集/有効・無効切替)を定期的に
再読込みし、ターゲットごとに独立したasyncioタスクで監視する。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .config import Target, TargetStore
from .fetcher import FetchError, fetch
from .matcher import SaleStatus, judge_from_html
from .notifier import Notification, notify
from .scheduler import compute_interval_sec
from .storage import StateStore

logger = logging.getLogger(__name__)

RECONCILE_INTERVAL_SEC = 5
MAX_ERROR_BACKOFF_MULTIPLIER = 5
MAX_INTERVAL_SEC = 600


async def _check_once(target: Target, state_store: StateStore) -> None:
    state = state_store.get(target.id)
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        html = await fetch(target.url, render_js=target.render_js, wait_selector=target.rule.selector)
    except FetchError as e:
        logger.warning("取得失敗 target=%s: %s", target.name, e)
        state.last_error = str(e)
        state.consecutive_errors += 1
        state.last_checked_at = now_iso
        state_store.save(state, event=f"error: {e}")
        return

    status, sample = judge_from_html(html, target.rule)
    state.last_error = None
    state.consecutive_errors = 0
    state.last_checked_at = now_iso
    prev_status = state.last_status

    if status.value != prev_status:
        logger.info("状態変化 target=%s: %s -> %s", target.name, prev_status, status.value)
        state.last_status_changed_at = now_iso
        state.last_status = status.value

        if status == SaleStatus.AVAILABLE:
            notification = Notification(
                title=f"🎫 受付開始かも: {target.name}",
                message=f"「{target.name}」で受付中を示すテキストを検知しました。\n判定テキスト: {sample}",
                url=target.url,
            )
            await notify(target.notify_channels, notification)
            state.last_notified_at = now_iso

        state_store.save(state, event=f"status={status.value}")
    else:
        state_store.save(state)


async def _worker(target: Target, state_store: StateStore, stop_event: asyncio.Event) -> None:
    logger.info("監視開始: %s (%s)", target.name, target.url)
    while not stop_event.is_set():
        try:
            await _check_once(target, state_store)
        except Exception:
            logger.exception("予期しないエラー target=%s", target.name)

        state = state_store.get(target.id)
        interval = compute_interval_sec(target, datetime.now(timezone.utc))
        if state.consecutive_errors:
            backoff = 2 ** min(state.consecutive_errors, MAX_ERROR_BACKOFF_MULTIPLIER)
            interval = min(interval * backoff, MAX_INTERVAL_SEC)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
    logger.info("監視停止: %s", target.name)


async def run_forever(
    store: TargetStore,
    state_store: StateStore,
    stop_event: asyncio.Event | None = None,
) -> None:
    stop_event = stop_event or asyncio.Event()
    tasks: dict[str, asyncio.Task] = {}
    task_stop_events: dict[str, asyncio.Event] = {}
    task_snapshot: dict[str, dict] = {}

    try:
        while not stop_event.is_set():
            targets = {t.id: t for t in store.list() if t.enabled}

            for tid in list(tasks.keys()):
                changed = tid not in targets or targets[tid].to_dict() != task_snapshot.get(tid)
                if changed:
                    task_stop_events[tid].set()
                    tasks.pop(tid, None)
                    task_stop_events.pop(tid, None)
                    task_snapshot.pop(tid, None)

            for tid, target in targets.items():
                if tid not in tasks:
                    ev = asyncio.Event()
                    task_stop_events[tid] = ev
                    task_snapshot[tid] = target.to_dict()
                    tasks[tid] = asyncio.create_task(_worker(target, state_store, ev))

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=RECONCILE_INTERVAL_SEC)
            except asyncio.TimeoutError:
                pass
    finally:
        for ev in task_stop_events.values():
            ev.set()
        if tasks:
            await asyncio.gather(*tasks.values(), return_exceptions=True)
