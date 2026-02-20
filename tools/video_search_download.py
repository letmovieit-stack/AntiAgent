"""
AntiAgent Tool — Video Search & Download.
Downloads videos using yt-dlp (primary) with Playwright fallback.
Supports Bilibili, Xiaohongshu, YouTube, and most video platforms.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

from server.config import settings
from server.logger import logger
from server.models import ToolResult
from tools.base_tool import BaseTool


class VideoSearchDownloadTool(BaseTool):
    name = "video_search_download"
    description = (
        "Download a video from a URL using yt-dlp. Supports Bilibili, Xiaohongshu, YouTube, "
        "and most video platforms. Provide the video URL and the video will be saved to the downloads folder."
    )
    is_long_running = True
    parameters_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The video URL to download (e.g., Bilibili, Xiaohongshu, YouTube link)",
            },
            "filename": {
                "type": "string",
                "description": "Optional custom filename for the downloaded video (without extension)",
            },
        },
        "required": ["url"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        url = params.get("url", "").strip()
        custom_filename = params.get("filename", "").strip()

        if not url:
            return ToolResult(success=False, message="No video URL provided.")

        downloads_dir = settings.DOWNLOADS_DIR
        downloads_dir.mkdir(parents=True, exist_ok=True)

        # Try yt-dlp first
        logger.info("Video download: trying yt-dlp for %s", url)
        result = await self._download_ytdlp(url, downloads_dir, custom_filename)

        if result.success:
            return result

        # Fallback: Playwright-based extraction
        logger.info("yt-dlp failed, trying Playwright fallback for %s", url)
        return await self._download_playwright_fallback(url, downloads_dir, custom_filename)

    async def _download_ytdlp(
        self, url: str, output_dir: Path, custom_filename: str
    ) -> ToolResult:
        """Download video using yt-dlp subprocess."""
        output_template = str(output_dir / (custom_filename or "%(title)s")) + ".%(ext)s"

        cmd = [
            str(settings.PROJECT_ROOT / "venv" / "Scripts" / "yt-dlp.exe"),
            "--no-playlist",
            "--merge-output-format", "mp4",
            "--output", output_template,
            "--print-json",
            "--no-warnings",
            "--socket-timeout", "30",
            url,
        ]

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(output_dir),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)

            stdout_text = stdout.decode("utf-8", errors="replace").strip()
            stderr_text = stderr.decode("utf-8", errors="replace").strip()

            if proc.returncode != 0:
                logger.warning("yt-dlp failed (exit %d): %s", proc.returncode, stderr_text[:500])
                return ToolResult(
                    success=False,
                    message=f"yt-dlp failed: {stderr_text[:300]}",
                )

            # Parse JSON output for video info
            info = self._parse_ytdlp_json(stdout_text)
            filename = info.get("filename", "unknown")
            title = info.get("title", "Unknown")
            duration = info.get("duration", 0)

            # Find the actual file
            actual_file = Path(filename) if Path(filename).exists() else self._find_latest_file(output_dir)
            filesize = actual_file.stat().st_size if actual_file and actual_file.exists() else 0

            return ToolResult(
                success=True,
                message=(
                    f"Video downloaded: {actual_file.name if actual_file else filename}\n"
                    f"Title: {title}\n"
                    f"Duration: {self._format_duration(duration)}\n"
                    f"Size: {self._format_size(filesize)}"
                ),
                data={
                    "path": str(actual_file) if actual_file else filename,
                    "title": title,
                    "duration": duration,
                    "size": filesize,
                },
            )

        except asyncio.TimeoutError:
            return ToolResult(success=False, message="Video download timed out (300s limit).")
        except FileNotFoundError:
            return ToolResult(success=False, message="yt-dlp not found. Install with: pip install yt-dlp")
        except Exception as e:
            return ToolResult(success=False, message=f"yt-dlp error: {e}")

    async def _download_playwright_fallback(
        self, url: str, output_dir: Path, custom_filename: str
    ) -> ToolResult:
        """Fallback: try to extract video URL using Playwright browser."""
        from server.main import browser_manager

        if not browser_manager.is_available:
            return ToolResult(
                success=False,
                message="Both yt-dlp and Playwright failed. Browser not available.",
            )

        page = None
        try:
            page = await browser_manager.new_page()

            # Navigate to URL
            logger.info("Playwright fallback: navigating to %s", url)
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)  # Let page load dynamic content

            # Try to find video elements
            video_src = await page.evaluate("""() => {
                // Check for <video> tags
                const videos = document.querySelectorAll('video');
                for (const v of videos) {
                    if (v.src) return v.src;
                    const source = v.querySelector('source');
                    if (source && source.src) return source.src;
                }
                // Check for og:video meta tag
                const meta = document.querySelector('meta[property="og:video"]');
                if (meta) return meta.content;
                const metaUrl = document.querySelector('meta[property="og:video:url"]');
                if (metaUrl) return metaUrl.content;
                return null;
            }""")

            if not video_src:
                await browser_manager.screenshot_on_error(page, "video_not_found")
                await page.close()
                return ToolResult(
                    success=False,
                    message="Could not find video source on the page. Neither yt-dlp nor browser extraction worked.",
                )

            # Download the video file
            logger.info("Found video source: %s", video_src[:100])
            filename = custom_filename or "video_download"
            ext = ".mp4"
            if ".mp4" in video_src:
                ext = ".mp4"
            elif ".m3u8" in video_src:
                await page.close()
                return ToolResult(
                    success=False,
                    message="Video uses HLS streaming (m3u8) — cannot download directly. Try a different URL.",
                )

            filepath = output_dir / f"{filename}{ext}"

            # Use page.request to download
            response = await page.request.get(video_src)
            body = await response.body()
            filepath.write_bytes(body)

            await page.close()

            return ToolResult(
                success=True,
                message=f"Video downloaded (via browser): {filepath.name}\nSize: {self._format_size(len(body))}",
                data={"path": str(filepath), "size": len(body), "method": "playwright"},
            )

        except Exception as e:
            logger.error("Playwright fallback error: %s", e, exc_info=True)
            if page:
                await browser_manager.screenshot_on_error(page, "video_download")
                try:
                    await page.close()
                except Exception:
                    pass
            return ToolResult(success=False, message=f"Browser fallback failed: {e}")

    # ── Helpers ─────────────────────────────────────────────

    @staticmethod
    def _parse_ytdlp_json(stdout: str) -> dict:
        """Parse yt-dlp --print-json output (may have multiple lines)."""
        for line in stdout.strip().split("\n"):
            line = line.strip()
            if line.startswith("{"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
        return {}

    @staticmethod
    def _find_latest_file(directory: Path) -> Path | None:
        """Find the most recently modified file in a directory."""
        files = sorted(directory.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files:
            if f.is_file() and f.suffix in (".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv"):
                return f
        return None

    @staticmethod
    def _format_duration(seconds: int | float) -> str:
        if not seconds:
            return "unknown"
        m, s = divmod(int(seconds), 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}h {m}m {s}s"
        return f"{m}m {s}s"

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 ** 2:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 ** 3:
            return f"{size_bytes / (1024**2):.1f} MB"
        return f"{size_bytes / (1024**3):.1f} GB"
