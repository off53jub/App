"""次回チェックまでの待機秒数を計算する(過剰アクセスを避けるアダプティブポーリング)。

発売予定時刻(sale_start_at)が分かっている場合、その前後だけ高頻度にチェックし、
それ以外の時間帯は低頻度にすることでサイトへの負荷とBOT検知リスクを抑える。
"""
from __future__ import annotations

from datetime import datetime

from .config import MIN_CHECK_INTERVAL_SEC, Target


def compute_interval_sec(target: Target, now: datetime) -> int:
    normal_interval = max(target.check_interval_sec, MIN_CHECK_INTERVAL_SEC)

    if not target.sale_start_at:
        return normal_interval

    try:
        sale_start = datetime.fromisoformat(target.sale_start_at)
    except ValueError:
        return normal_interval

    # tzinfoの有無を揃えて比較する
    if sale_start.tzinfo is not None and now.tzinfo is None:
        now = now.astimezone(sale_start.tzinfo)
    elif sale_start.tzinfo is None and now.tzinfo is not None:
        now = now.replace(tzinfo=None)

    delta_sec = abs((sale_start - now).total_seconds())
    if delta_sec <= target.burst_window_sec:
        return max(target.burst_interval_sec, MIN_CHECK_INTERVAL_SEC)

    return normal_interval
