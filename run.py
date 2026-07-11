#!/usr/bin/env python3
"""Ticket Watcher エントリポイント。

使い方:
  python run.py web                # ダッシュボード(+バックグラウンド監視)を起動
  python run.py watch              # ダッシュボードなし、監視ループのみ起動(サーバー常駐向け)
  python run.py list               # 監視対象と現在の状態を一覧表示
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from dotenv import load_dotenv


def cmd_web(args: argparse.Namespace) -> None:
    import uvicorn

    uvicorn.run("ticket_watcher.web:app", host=args.host, port=args.port, reload=False)


def cmd_watch(args: argparse.Namespace) -> None:
    from ticket_watcher.config import TargetStore
    from ticket_watcher.storage import StateStore
    from ticket_watcher.watcher import run_forever

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    store = TargetStore()
    state_store = StateStore()

    if not store.list():
        print("監視対象が登録されていません。先に `python run.py web` でダッシュボードから追加するか、"
              "config/targets.json を編集してください。", file=sys.stderr)

    try:
        asyncio.run(run_forever(store, state_store))
    except KeyboardInterrupt:
        print("\n停止しました。")


def cmd_list(args: argparse.Namespace) -> None:
    from ticket_watcher.config import TargetStore
    from ticket_watcher.storage import StateStore

    store = TargetStore()
    state_store = StateStore()
    targets = store.list()
    if not targets:
        print("監視対象はまだありません。")
        return
    for t in targets:
        s = state_store.get(t.id)
        flag = "ON " if t.enabled else "OFF"
        print(f"[{flag}] {s.last_status:11} {t.name}  ({t.url})  last_checked={s.last_checked_at}")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Ticket Watcher")
    sub = parser.add_subparsers(dest="command", required=True)

    p_web = sub.add_parser("web", help="ダッシュボード+監視ループを起動")
    p_web.add_argument("--host", default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=8000)
    p_web.set_defaults(func=cmd_web)

    p_watch = sub.add_parser("watch", help="監視ループのみ起動(ダッシュボードなし)")
    p_watch.set_defaults(func=cmd_watch)

    p_list = sub.add_parser("list", help="監視対象と状態を一覧表示")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
