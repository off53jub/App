"""ページの取得結果から販売状態を判定する純粋関数群(テストしやすいようにI/Oを含まない)。"""
from __future__ import annotations

from enum import Enum

from bs4 import BeautifulSoup

from .config import MatchRule


class SaleStatus(str, Enum):
    AVAILABLE = "available"      # 受付中・申し込み可能
    UNAVAILABLE = "unavailable"  # 受付前 or 完売など
    UNKNOWN = "unknown"          # 判定材料が見つからない(セレクタ不一致など)


def extract_text(html: str, selector: str | None) -> str:
    """HTML から判定対象のテキストを抜き出す。selector未指定ならページ全体。"""
    soup = BeautifulSoup(html, "html.parser")
    if selector:
        nodes = soup.select(selector)
        if not nodes:
            return ""
        return "\n".join(n.get_text(separator=" ", strip=True) for n in nodes)
    return soup.get_text(separator=" ", strip=True)


def judge_status(text: str, rule: MatchRule) -> SaleStatus:
    """テキストとルールから SaleStatus を判定する。

    優先順位: unavailable_if_contains に一致 → UNAVAILABLE
              available_if_contains に一致  → AVAILABLE
              どちらにも一致しない          → UNKNOWN
    """
    if not text:
        return SaleStatus.UNKNOWN

    if any(kw in text for kw in rule.unavailable_if_contains if kw):
        return SaleStatus.UNAVAILABLE

    if any(kw in text for kw in rule.available_if_contains if kw):
        return SaleStatus.AVAILABLE

    return SaleStatus.UNKNOWN


def judge_from_html(html: str, rule: MatchRule) -> tuple[SaleStatus, str]:
    """HTML全体からステータスを判定し、(status, 抽出テキストの先頭200文字)を返す。"""
    text = extract_text(html, rule.selector)
    status = judge_status(text, rule)
    return status, text[:200]
