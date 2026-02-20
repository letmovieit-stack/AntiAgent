"""
AntiAgent Server — FastAPI Application Entry Point.
"""

from __future__ import annotations

import asyncio
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from server.config import settings, Settings
from server.executor import Executor
from server.llm_planner import LLMPlanner
from server.logger import logger
from server.models import HealthResponse, TaskStatus
from server.task_queue import TaskQueue
from server.tool_registry import ToolRegistry
from server.browser_manager import BrowserManager

# ── Shared instances (imported by routers) ───────────────────
llm_planner = LLMPlanner()
tool_registry = ToolRegistry()
executor = Executor(tool_registry)
task_queue = TaskQueue()
browser_manager = BrowserManager()

_start_time = time.time()
_worker_task: asyncio.Task | None = None

# ── FastAPI app ──────────────────────────────────────────────
app = FastAPI(
    title="AntiAgent Server",
    description="Private local AI automation server",
    version="0.2.0",
)

# CORS — allow chat UI from any origin (Tailscale access)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Lifecycle ────────────────────────────────────────────────

@app.on_event("startup")
async def startup() -> None:
    global _worker_task
    logger.info("AntiAgent Server starting...")

    # Create required directories
    Settings.ensure_directories()

    # Discover and register tools
    tool_registry.discover()
    logger.info("Registered %d tool(s): %s", len(tool_registry.tool_names), tool_registry.tool_names)

    # Initialise task queue (SQLite)
    await task_queue.init()

    # Check Ollama connection (with retry)
    connected = await _wait_for_ollama(max_wait=30)
    if connected:
        logger.info("Ollama connected at %s (model: %s)", settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
    else:
        logger.warning("Ollama not reachable at %s — LLM features will fail until it's available",
                       settings.OLLAMA_BASE_URL)

    # Initialise browser (Playwright)
    await browser_manager.init()

    # Start background worker
    _worker_task = asyncio.create_task(_background_worker())
    logger.info("Background task worker started")

    # Schedule periodic cleanup
    asyncio.create_task(_periodic_cleanup())


@app.on_event("shutdown")
async def shutdown() -> None:
    global _worker_task
    logger.info("AntiAgent Server shutting down...")

    # Cancel the background worker
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
        logger.info("Background worker stopped")

    # Close task queue
    await task_queue.close()

    # Close browser
    await browser_manager.close()

    logger.info("Shutdown complete")


# ── Background Worker ───────────────────────────────────────

async def _background_worker() -> None:
    """Poll the task queue and execute queued tasks."""
    logger.info("Worker loop started — polling every 1s")
    while True:
        try:
            item = await task_queue.get_next_queued()
            if item is None:
                await asyncio.sleep(1)
                continue

            task_info, plan = item
            tid = task_info.task_id

            logger.info("Worker picked up task %s", tid)
            await task_queue.update_task(tid, status=TaskStatus.RUNNING, progress="Executing tools...")

            try:
                result = await executor.execute_plan(plan)
                await task_queue.update_task(
                    tid,
                    status=TaskStatus.COMPLETED,
                    progress="Done",
                    result=result,
                )
                logger.info("Task %s completed", tid)
            except Exception as e:
                logger.error("Task %s failed: %s", tid, e, exc_info=True)
                await task_queue.update_task(
                    tid,
                    status=TaskStatus.FAILED,
                    progress="Failed",
                    error=str(e),
                )

        except asyncio.CancelledError:
            logger.info("Worker cancelled")
            break
        except Exception as e:
            logger.error("Worker loop error: %s", e, exc_info=True)
            await asyncio.sleep(2)


# ── Ollama Retry ─────────────────────────────────────────────

async def _wait_for_ollama(max_wait: int = 30) -> bool:
    """Try connecting to Ollama with retries."""
    for attempt in range(max_wait // 3):
        connected = await llm_planner.check_connection()
        if connected:
            return True
        if attempt < (max_wait // 3) - 1:
            logger.info("Ollama not ready, retrying in 3s... (attempt %d)", attempt + 1)
            await asyncio.sleep(3)
    return False


# ── Periodic Cleanup ─────────────────────────────────────────

async def _periodic_cleanup() -> None:
    """Clean up old completed tasks every 6 hours."""
    while True:
        await asyncio.sleep(6 * 3600)
        try:
            await task_queue.cleanup_old_tasks()
        except Exception as e:
            logger.error("Cleanup error: %s", e)


# ── Health endpoint ──────────────────────────────────────────

@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Health check: server status, Ollama connectivity, uptime."""
    connected = await llm_planner.check_connection()
    return HealthResponse(
        status="ok",
        ollama="connected" if connected else "disconnected",
        version="0.2.0",
        uptime_seconds=round(time.time() - _start_time, 1),
    )


# ── Register routers ────────────────────────────────────────

from server.router_chat import router as chat_router
from server.router_tools import router as tools_router
from server.router_tasks import router as tasks_router
from server.router_files import router as files_router

app.include_router(chat_router)
app.include_router(tools_router)
app.include_router(tasks_router)
app.include_router(files_router)


# ── Serve static chat UI ────────────────────────────────────

_web_dir = settings.PROJECT_ROOT / "web"
if _web_dir.exists():
    app.mount("/", StaticFiles(directory=str(_web_dir), html=True), name="web")
    logger.info("Serving chat UI from %s", _web_dir)
