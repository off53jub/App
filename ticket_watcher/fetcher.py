"""ページ取得。静的取得(httpx)とJSレンダリング取得(Playwright)の両対応。

大手チケットサイトはJSで描画されることが多いため既定はrender_js=Trueだが、
軽量な自社予約フォームなどはrender_js=Falseで高速・低負荷に取得できる。
"""
from __future__ import annotations

import asyncio

import httpx

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 TicketWatcher/0.1 (personal-use monitor)"
)

DEFAULT_TIMEOUT_SEC = 15.0


class FetchError(RuntimeError):
    pass


async def fetch_static(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> str:
    """JS実行なしでHTMLを取得する(軽量・高速)。"""
    async with httpx.AsyncClient(
        headers={"User-Agent": DEFAULT_USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPError as e:
            raise FetchError(f"static fetch failed: {url}: {e}") from e


class BrowserPool:
    """Playwrightのブラウザインスタンスをプロセス内で使い回すヘルパー(遅延初期化)。"""

    _lock = asyncio.Lock()
    _playwright = None
    _browser = None

    @classmethod
    async def get_browser(cls):
        async with cls._lock:
            if cls._browser is None:
                from playwright.async_api import async_playwright

                cls._playwright = await async_playwright().start()
                cls._browser = await cls._playwright.chromium.launch(headless=True)
            return cls._browser

    @classmethod
    async def close(cls) -> None:
        async with cls._lock:
            if cls._browser is not None:
                await cls._browser.close()
                cls._browser = None
            if cls._playwright is not None:
                await cls._playwright.stop()
                cls._playwright = None


async def fetch_rendered(
    url: str,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    wait_selector: str | None = None,
) -> str:
    """PlaywrightでJSレンダリング後のHTMLを取得する。"""
    browser = await BrowserPool.get_browser()
    context = await browser.new_context(user_agent=DEFAULT_USER_AGENT)
    try:
        page = await context.new_page()
        try:
            await page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            if wait_selector:
                try:
                    await page.wait_for_selector(wait_selector, timeout=timeout * 1000)
                except Exception:
                    pass  # セレクタ未検出でも現状のHTMLで判定させる(UNKNOWN扱いになる)
            else:
                await page.wait_for_timeout(800)
            return await page.content()
        finally:
            await page.close()
    except Exception as e:
        raise FetchError(f"rendered fetch failed: {url}: {e}") from e
    finally:
        await context.close()


async def fetch(
    url: str,
    render_js: bool,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    wait_selector: str | None = None,
) -> str:
    if render_js:
        return await fetch_rendered(url, timeout=timeout, wait_selector=wait_selector)
    return await fetch_static(url, timeout=timeout)
