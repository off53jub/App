"""監視対象(ターゲット)と通知設定の読み込み・保存。"""
from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

# 過剰アクセス防止のための下限。これより短い間隔は設定できない。
MIN_CHECK_INTERVAL_SEC = 5
# sale_start_at 設定時、通常時(平常巡回)に使うデフォルト間隔。
DEFAULT_IDLE_INTERVAL_SEC = 300

DEFAULT_CONFIG_PATH = Path(os.environ.get("TICKET_WATCHER_CONFIG", "config/targets.json"))


@dataclass
class MatchRule:
    """ページの状態判定ルール。

    selector 配下のテキスト(未指定ならページ全体)に対して
    available_if_contains のいずれかを含み、かつ
    unavailable_if_contains をどれも含まない場合に「受付中」とみなす。
    """

    selector: str | None = None
    available_if_contains: list[str] = field(default_factory=lambda: ["受付中", "販売中", "予約受付中"])
    unavailable_if_contains: list[str] = field(default_factory=lambda: ["完売", "販売終了", "受付終了", "SOLD OUT"])

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "MatchRule":
        return cls(
            selector=d.get("selector"),
            available_if_contains=list(d.get("available_if_contains", cls().available_if_contains)),
            unavailable_if_contains=list(d.get("unavailable_if_contains", cls().unavailable_if_contains)),
        )


@dataclass
class Target:
    """監視対象1件。"""

    id: str
    name: str
    url: str
    rule: MatchRule = field(default_factory=MatchRule)
    render_js: bool = True
    check_interval_sec: int = 60
    sale_start_at: str | None = None  # ISO8601, 例: "2026-08-01T10:00:00+09:00"
    burst_window_sec: int = 300  # sale_start_at の前後この秒数だけ高頻度チェック
    burst_interval_sec: int = MIN_CHECK_INTERVAL_SEC
    notify_channels: list[str] = field(default_factory=lambda: ["ntfy"])
    enabled: bool = True

    def __post_init__(self) -> None:
        self.check_interval_sec = max(self.check_interval_sec, MIN_CHECK_INTERVAL_SEC)
        self.burst_interval_sec = max(self.burst_interval_sec, MIN_CHECK_INTERVAL_SEC)
        if isinstance(self.rule, dict):
            self.rule = MatchRule.from_dict(self.rule)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Target":
        d = dict(d)
        d["rule"] = MatchRule.from_dict(d.get("rule") or {})
        d.setdefault("id", uuid.uuid4().hex[:12])
        return cls(**d)


class TargetStore:
    """監視対象の永続化(JSONファイル)を担当。スレッドセーフ。"""

    def __init__(self, path: Path | str = DEFAULT_CONFIG_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8") as f:
            content = f.read().strip()
            return json.loads(content) if content else []

    def _write(self, items: list[dict[str, Any]]) -> None:
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)

    def list(self) -> list[Target]:
        with self._lock:
            return [Target.from_dict(d) for d in self._read()]

    def get(self, target_id: str) -> Target | None:
        for t in self.list():
            if t.id == target_id:
                return t
        return None

    def add(self, target: Target) -> Target:
        with self._lock:
            items = self._read()
            items.append(target.to_dict())
            self._write(items)
        return target

    def update(self, target: Target) -> Target:
        with self._lock:
            items = self._read()
            for i, d in enumerate(items):
                if d.get("id") == target.id:
                    items[i] = target.to_dict()
                    break
            else:
                items.append(target.to_dict())
            self._write(items)
        return target

    def delete(self, target_id: str) -> bool:
        with self._lock:
            items = self._read()
            new_items = [d for d in items if d.get("id") != target_id]
            changed = len(new_items) != len(items)
            if changed:
                self._write(new_items)
        return changed
