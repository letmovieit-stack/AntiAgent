"""
AntiAgent — SQLite-backed Task Queue.
Persistent task storage with async operations via aiosqlite.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

import aiosqlite

from server.config import settings
from server.logger import logger
from server.models import ActionPlan, TaskInfo, TaskStatus, ToolCall


class TaskQueue:
    """Async SQLite-backed task queue for background job management."""

    def __init__(self) -> None:
        self._db_path = str(settings.TASK_DB_PATH)
        self._db: aiosqlite.Connection | None = None

    # ── Lifecycle ────────────────────────────────────────────

    async def init(self) -> None:
        """Open database and create tables if needed."""
        settings.TASK_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._db_path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                task_id       TEXT PRIMARY KEY,
                status        TEXT NOT NULL DEFAULT 'queued',
                user_message  TEXT NOT NULL DEFAULT '',
                created_at    TEXT NOT NULL,
                updated_at    TEXT NOT NULL,
                progress      TEXT NOT NULL DEFAULT '',
                tool_calls    TEXT NOT NULL DEFAULT '[]',
                plan_json     TEXT NOT NULL DEFAULT '{}',
                result        TEXT,
                error         TEXT
            )
        """)
        await self._db.commit()
        logger.info("Task queue initialised — db: %s", self._db_path)

    async def close(self) -> None:
        """Close the database connection."""
        if self._db:
            await self._db.close()
            self._db = None

    # ── CRUD ─────────────────────────────────────────────────

    async def create_task(
        self,
        user_message: str,
        plan: ActionPlan,
    ) -> TaskInfo:
        """Create a new task from an action plan. Returns the TaskInfo."""
        task = TaskInfo(
            user_message=user_message,
            tool_calls=plan.tool_calls,
        )
        plan_dict = plan.model_dump(mode="json")

        await self._db.execute(
            """INSERT INTO tasks
               (task_id, status, user_message, created_at, updated_at,
                progress, tool_calls, plan_json, result, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task.task_id,
                task.status.value,
                task.user_message,
                task.created_at.isoformat(),
                task.updated_at.isoformat(),
                task.progress,
                json.dumps([tc.model_dump(mode="json") for tc in task.tool_calls]),
                json.dumps(plan_dict),
                None,
                None,
            ),
        )
        await self._db.commit()
        logger.info("Task created: %s (tools: %d)", task.task_id, len(task.tool_calls))
        return task

    async def update_task(
        self,
        task_id: str,
        *,
        status: TaskStatus | None = None,
        progress: str | None = None,
        result: Any | None = None,
        error: str | None = None,
    ) -> None:
        """Update specific fields on a task."""
        fields: list[str] = []
        values: list[Any] = []

        if status is not None:
            fields.append("status = ?")
            values.append(status.value)
        if progress is not None:
            fields.append("progress = ?")
            values.append(progress)
        if result is not None:
            fields.append("result = ?")
            values.append(json.dumps(result) if not isinstance(result, str) else result)
        if error is not None:
            fields.append("error = ?")
            values.append(error)

        if not fields:
            return

        fields.append("updated_at = ?")
        values.append(datetime.now().isoformat())
        values.append(task_id)

        await self._db.execute(
            f"UPDATE tasks SET {', '.join(fields)} WHERE task_id = ?",
            values,
        )
        await self._db.commit()

    async def get_task(self, task_id: str) -> TaskInfo | None:
        """Get a single task by ID."""
        async with self._db.execute(
            "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return self._row_to_task(row)

    async def list_tasks(self, limit: int = 50) -> list[TaskInfo]:
        """List tasks, newest first."""
        async with self._db.execute(
            "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_task(row) for row in rows]

    async def get_next_queued(self) -> tuple[TaskInfo, ActionPlan] | None:
        """Pick up the oldest queued task for execution. Returns (task, plan) or None."""
        async with self._db.execute(
            "SELECT * FROM tasks WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1"
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None

            task = self._row_to_task(row)
            plan_dict = json.loads(row["plan_json"])
            plan = ActionPlan(**plan_dict)
            return task, plan

    async def delete_task(self, task_id: str) -> bool:
        """Delete a task. Returns True if deleted."""
        cursor = await self._db.execute(
            "DELETE FROM tasks WHERE task_id = ?", (task_id,)
        )
        await self._db.commit()
        return cursor.rowcount > 0

    async def cleanup_old_tasks(self, days: int | None = None) -> int:
        """Remove completed/failed tasks older than N days. Returns count deleted."""
        days = days or settings.TASK_CLEANUP_DAYS
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await self._db.execute(
            "DELETE FROM tasks WHERE status IN ('completed', 'failed', 'cancelled') AND created_at < ?",
            (cutoff,),
        )
        await self._db.commit()
        if cursor.rowcount > 0:
            logger.info("Cleaned up %d old tasks", cursor.rowcount)
        return cursor.rowcount

    # ── Helpers ───────────────────────────────────────────────

    @staticmethod
    def _row_to_task(row: aiosqlite.Row) -> TaskInfo:
        """Convert a database row to a TaskInfo model."""
        tool_calls_raw = json.loads(row["tool_calls"])
        tool_calls = [ToolCall(**tc) for tc in tool_calls_raw]

        result_raw = row["result"]
        if result_raw is not None:
            try:
                result_raw = json.loads(result_raw)
            except (json.JSONDecodeError, TypeError):
                pass  # keep as string

        return TaskInfo(
            task_id=row["task_id"],
            status=TaskStatus(row["status"]),
            user_message=row["user_message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            progress=row["progress"],
            tool_calls=tool_calls,
            result=result_raw,
            error=row["error"],
        )
