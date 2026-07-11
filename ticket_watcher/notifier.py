"""状態が『受付中』に変化した瞬間に飛ばす通知バックエンド群。

対応チャンネル:
  - ntfy   : https://ntfy.sh (アカウント登録不要・スマホアプリでプッシュ通知が届く。推奨デフォルト)
  - discord: Discord Webhook
  - email  : SMTP経由でのメール送信
  - console: 何も設定しなくても動く、ログ出力のみのフォールバック(動作確認・テスト用)

LINE Notify は 2025-03-31 にサービス終了済みのため対応しない
(代替する場合は LINE公式アカウント + Messaging API のpush送信が必要)。
"""
from __future__ import annotations

import asyncio
import logging
import os
import smtplib
from dataclasses import dataclass
from email.mime.text import MIMEText
from email.utils import formatdate
from typing import Protocol

import httpx

logger = logging.getLogger(__name__)


@dataclass
class Notification:
    title: str
    message: str
    url: str


class Notifier(Protocol):
    async def send(self, notification: Notification) -> None: ...


class ConsoleNotifier:
    """外部サービス未設定時のフォールバック。標準ログに出力するだけ。"""

    async def send(self, notification: Notification) -> None:
        logger.info("[NOTIFY:console] %s - %s (%s)", notification.title, notification.message, notification.url)


class NtfyNotifier:
    """ntfy.sh へJSON publish APIで送信。日本語はUTF-8ボディで送るためヘッダーエンコード問題を回避する。"""

    def __init__(self, topic: str | None = None, server: str | None = None):
        self.topic = topic or os.environ.get("NTFY_TOPIC")
        self.server = (server or os.environ.get("NTFY_SERVER", "https://ntfy.sh")).rstrip("/")

    async def send(self, notification: Notification) -> None:
        if not self.topic:
            logger.warning("NTFY_TOPIC 未設定のため ntfy 通知をスキップしました")
            return
        payload = {
            "topic": self.topic,
            "title": notification.title,
            "message": notification.message,
            "click": notification.url,
            "priority": 5,
            "tags": ["rotating_light", "ticket"],
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{self.server}/", json=payload)
            resp.raise_for_status()


class DiscordNotifier:
    """Discord Webhook 経由で通知。"""

    def __init__(self, webhook_url: str | None = None):
        self.webhook_url = webhook_url or os.environ.get("DISCORD_WEBHOOK_URL")

    async def send(self, notification: Notification) -> None:
        if not self.webhook_url:
            logger.warning("DISCORD_WEBHOOK_URL 未設定のため Discord 通知をスキップしました")
            return
        payload = {
            "content": "@here" if os.environ.get("DISCORD_MENTION_HERE", "1") == "1" else None,
            "embeds": [
                {
                    "title": notification.title,
                    "description": notification.message,
                    "url": notification.url,
                    "color": 0xE74C3C,
                }
            ],
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(self.webhook_url, json=payload)
            resp.raise_for_status()


class EmailNotifier:
    """SMTP経由でのメール通知。"""

    def __init__(self) -> None:
        self.host = os.environ.get("SMTP_HOST")
        self.port = int(os.environ.get("SMTP_PORT", "587"))
        self.user = os.environ.get("SMTP_USER")
        self.password = os.environ.get("SMTP_PASSWORD")
        self.to_addr = os.environ.get("SMTP_TO") or self.user
        self.from_addr = os.environ.get("SMTP_FROM") or self.user

    def _send_sync(self, notification: Notification) -> None:
        msg = MIMEText(f"{notification.message}\n\n{notification.url}", _charset="utf-8")
        msg["Subject"] = notification.title
        msg["From"] = self.from_addr
        msg["To"] = self.to_addr
        msg["Date"] = formatdate(localtime=True)
        with smtplib.SMTP(self.host, self.port, timeout=15) as server:
            server.starttls()
            if self.user and self.password:
                server.login(self.user, self.password)
            server.sendmail(self.from_addr, [self.to_addr], msg.as_string())

    async def send(self, notification: Notification) -> None:
        if not (self.host and self.to_addr and self.from_addr):
            logger.warning("SMTP設定が不足しているため メール通知をスキップしました")
            return
        await asyncio.to_thread(self._send_sync, notification)


_REGISTRY: dict[str, Notifier] = {
    "console": ConsoleNotifier(),
    "ntfy": NtfyNotifier(),
    "discord": DiscordNotifier(),
    "email": EmailNotifier(),
}


async def notify(channels: list[str], notification: Notification) -> None:
    """指定チャンネル全てに並行送信する。1チャンネルの失敗が他をブロックしないようにする。"""
    if not channels:
        channels = ["console"]

    async def _send_one(channel: str) -> None:
        backend = _REGISTRY.get(channel)
        if backend is None:
            logger.warning("未知の通知チャンネル: %s", channel)
            return
        try:
            await backend.send(notification)
        except Exception:
            logger.exception("通知送信に失敗しました: channel=%s", channel)

    await asyncio.gather(*(_send_one(c) for c in channels))
