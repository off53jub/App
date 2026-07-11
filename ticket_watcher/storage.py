"""監視対象ごとの直近状態・通知履歴・チェック履歴の永続化(JSONファイル、スレッドセーフ)。"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

DEFAULT_STATE_PATH = Path(os.environ.get("TICKET_WATCHER_STATE", "data/state.json"))
MAX_LOG_ENTRIES_PER_TARGET = 50


@dataclass
class TargetState:
    target_id: str
    last_status: str = "unknown"
    last_checked_at: str | None = None
    last_status_changed_at: str | None = None
    last_notified_at: str | None = None
    last_error: str | None = None
    consecutive_errors: int = 0
    log: list[dict[str, Any]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.log is None:
            self.log = []


class StateStore:
    def __init__(self, path: Path | str = DEFAULT_STATE_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({})

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as f:
            content = f.read().strip()
            return json.loads(content) if content else {}

    def _write(self, data: dict[str, Any]) -> None:
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)

    def get(self, target_id: str) -> TargetState:
        with self._lock:
            data = self._read()
            raw = data.get(target_id)
            if raw is None:
                return TargetState(target_id=target_id)
            return TargetState(**raw)

    def save(self, state: TargetState, event: str | None = None) -> None:
        with self._lock:
            data = self._read()
            if event:
                state.log = ([*(state.log or []), {"at": state.last_checked_at, "event": event}])[
                    -MAX_LOG_ENTRIES_PER_TARGET:
                ]
            data[state.target_id] = asdict(state)
            self._write(data)

    def delete(self, target_id: str) -> None:
        with self._lock:
            data = self._read()
            if target_id in data:
                del data[target_id]
                self._write(data)

    def all(self) -> dict[str, TargetState]:
        with self._lock:
            data = self._read()
        return {k: TargetState(**v) for k, v in data.items()}
