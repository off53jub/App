"""首都圏グルメ週刊レポート - メインスクリプト

Anthropic Claude API (Opus 4.7 + Web Search) で首都圏のグルメ情報を
リサーチし、LINE Messaging API でユーザーに配信する。

使い方:
    python main.py --dry-run      # コンソールに出力（LINE 送信なし）
    python main.py                # LINE に配信

環境変数:
    ANTHROPIC_API_KEY              必須
    LINE_CHANNEL_ACCESS_TOKEN      LINE 配信時に必須
    LINE_USER_ID                   LINE 配信時に必須
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import anthropic
import requests

PROMPT_PATH = Path(__file__).parent / "prompt.md"
MODEL = "claude-opus-4-7"
MAX_TOKENS = 4096
WEB_SEARCH_MAX_USES = 10
LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
LINE_TEXT_LIMIT = 5000


def load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def generate_report(api_key: str) -> str:
    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        tools=[
            {
                "type": "web_search_20250305",
                "name": "web_search",
                "max_uses": WEB_SEARCH_MAX_USES,
            }
        ],
        messages=[{"role": "user", "content": load_prompt()}],
    )

    text_parts: list[str] = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            text_parts.append(block.text)
    return "\n".join(text_parts).strip()


def send_to_line(message: str, token: str, user_id: str) -> None:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload = {
        "to": user_id,
        "messages": [{"type": "text", "text": message[:LINE_TEXT_LIMIT]}],
    }
    response = requests.post(LINE_PUSH_URL, json=payload, headers=headers, timeout=30)
    response.raise_for_status()


def main() -> int:
    parser = argparse.ArgumentParser(description="首都圏グルメ週刊レポート")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="レポートをコンソールに出力し、LINE には送信しない",
    )
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY が設定されていません", file=sys.stderr)
        return 1

    print("レポートを生成中... (Web検索を含むため1〜2分かかります)", file=sys.stderr)
    report = generate_report(api_key)

    if args.dry_run:
        print(report)
        return 0

    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
    user_id = os.environ.get("LINE_USER_ID")
    if not token or not user_id:
        print(
            "ERROR: LINE_CHANNEL_ACCESS_TOKEN / LINE_USER_ID が未設定です",
            file=sys.stderr,
        )
        return 1

    send_to_line(report, token, user_id)
    print("LINE に配信しました", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
