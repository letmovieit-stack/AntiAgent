"""
AntiAgent — Tasks Router.
Endpoints for task status tracking (background jobs).
SQLite-backed via TaskQueue.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from server.models import TaskInfo

router = APIRouter(prefix="/api", tags=["tasks"])


def _get_queue():
    """Lazy import to avoid circular dependency."""
    from server.main import task_queue
    return task_queue


@router.get("/tasks", response_model=list[TaskInfo])
async def list_tasks() -> list[TaskInfo]:
    """Return all tasks, newest first (max 50)."""
    queue = _get_queue()
    return await queue.list_tasks(limit=50)


@router.get("/tasks/{task_id}", response_model=TaskInfo)
async def get_task(task_id: str) -> TaskInfo:
    """Return a single task by ID."""
    queue = _get_queue()
    task = await queue.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    return task


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str) -> dict:
    """Delete/cancel a task by ID."""
    queue = _get_queue()
    deleted = await queue.delete_task(task_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found")
    return {"deleted": True, "task_id": task_id}
