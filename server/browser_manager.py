"""
AntiAgent — Playwright Browser Manager.
Singleton async browser context with persistent profile support and auto-reconnect.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any

from server.config import settings
from server.logger import logger


class BrowserManager:
    """Manage a single Playwright browser instance shared across tools."""

    def __init__(self) -> None:
        self._playwright: Any = None
        self._browser: Any = None
        self._lock = asyncio.Lock()
        self._profile_dir = str(settings.BROWSER_PROFILE_DIR)
        self._headless = settings.BROWSER_HEADLESS
        self._available = False

    async def init(self) -> None:
        """Launch Playwright and Chromium."""
        async with self._lock:
            await self._launch()

    async def _launch(self) -> None:
        """Internal: start Playwright + Chromium context."""
        # Close existing if any
        await self._cleanup()
        try:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=self._profile_dir,
                headless=self._headless,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                ],
            )
            Path(self._profile_dir).mkdir(parents=True, exist_ok=True)
            self._available = True
            logger.info("Browser manager initialised (headless=%s, profile=%s)",
                        self._headless, self._profile_dir)
        except Exception as e:
            logger.warning("Browser manager failed to init: %s (browser tools will be unavailable)", e)
            self._available = False
            self._browser = None

    async def _cleanup(self) -> None:
        """Internal: close existing browser and playwright."""
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
        self._available = False

    async def close(self) -> None:
        """Shut down the browser and Playwright."""
        async with self._lock:
            await self._cleanup()
        logger.info("Browser manager closed")

    @property
    def is_available(self) -> bool:
        return self._available

    async def new_page(self):
        """Create a new page. Auto-reconnects if the context is stale."""
        async with self._lock:
            # Try to create a page; if the context is dead, relaunch
            for attempt in range(2):
                if not self._browser or not self._available:
                    if attempt == 0:
                        logger.info("Browser context unavailable, relaunching...")
                        await self._launch()
                    else:
                        raise RuntimeError("Browser not available after relaunch.")

                try:
                    page = await self._browser.new_page()
                    return page
                except Exception as e:
                    logger.warning("new_page failed (attempt %d): %s — relaunching browser", attempt + 1, e)
                    self._available = False
                    if attempt == 0:
                        await self._launch()
                    else:
                        raise RuntimeError(f"Browser not available after relaunch: {e}")

    async def screenshot_on_error(self, page, context: str = "error") -> str | None:
        """Take a screenshot for debugging. Returns path or None."""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = settings.LOGS_DIR / f"screenshot_{context}_{timestamp}.png"
            await page.screenshot(path=str(path), full_page=True)
            logger.info("Error screenshot saved: %s", path)
            return str(path)
        except Exception as e:
            logger.warning("Failed to save screenshot: %s", e)
            return None
