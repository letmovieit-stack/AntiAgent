"""
AntiAgent Server — Pydantic Models.
Shared request/response schemas for the API.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ── Chat ─────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """Incoming chat message from the user."""
    message: str = Field(..., min_length=1, description="User's message text")


class ToolCall(BaseModel):
    """A single tool invocation planned by the LLM."""
    tool: str = Field(..., description="Registered tool name")
    params: dict[str, Any] = Field(default_factory=dict, description="Parameters for the tool")


class ActionPlan(BaseModel):
    """Structured plan produced by the LLM before execution."""
    thinking: str = Field(default="", description="LLM's reasoning about what to do")
    tool_calls: list[ToolCall] = Field(default_factory=list, description="Ordered list of tool calls")
    direct_response: str | None = Field(default=None, description="Direct text response (no tool needed)")


class ChatResponse(BaseModel):
    """Response sent back to the chat UI."""
    message: str = Field(..., description="Response text to display")
    task_id: str | None = Field(default=None, description="Task ID if a background job was created")
    tool_calls: list[ToolCall] = Field(default_factory=list, description="Tools that were/will be executed")


# ── Tasks ────────────────────────────────────────────────────

class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskInfo(BaseModel):
    """Status and result of a background task."""
    task_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: TaskStatus = TaskStatus.QUEUED
    user_message: str = Field(default="", description="Original user message that created this task")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    progress: str = Field(default="", description="Human-readable progress message")
    tool_calls: list[ToolCall] = Field(default_factory=list)
    result: Any = None
    error: str | None = None


# ── Tools ────────────────────────────────────────────────────

class ToolInfo(BaseModel):
    """Metadata about a registered tool (for GET /api/tools)."""
    name: str
    description: str
    parameters_schema: dict[str, Any]


class ToolResult(BaseModel):
    """Result returned by a tool execution."""
    success: bool = True
    message: str = ""
    data: Any = None


# ── Health ───────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    ollama: str = "unknown"
    version: str = "0.1.0"
    uptime_seconds: float = 0.0
