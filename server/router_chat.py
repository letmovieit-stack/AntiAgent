"""
AntiAgent — Chat Router.
Handles POST /api/chat: user message → LLM plan → execute → response.
Two-path dispatch: direct/llm_reply runs sync, tool calls go to background queue.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from server.logger import logger
from server.models import ChatRequest, ChatResponse

router = APIRouter(prefix="/api", tags=["chat"])


def _get_deps():
    """Lazy import to avoid circular dependency at module level."""
    from server.main import llm_planner, tool_registry, executor, task_queue
    return llm_planner, tool_registry, executor, task_queue


def _is_fast_path(plan) -> bool:
    """
    Determine if a plan should execute synchronously (fast path).
    Fast path: direct response OR only llm_reply tool calls.
    """
    if plan.direct_response:
        return True
    if all(tc.tool == "llm_reply" for tc in plan.tool_calls):
        return True
    return False


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Main chat endpoint.
    1. Send user message + tool list to LLM
    2. Parse structured ActionPlan
    3. Fast path → execute sync and return result
    4. Slow path → enqueue as background task, return task_id
    """
    llm_planner, tool_registry, executor, task_queue = _get_deps()

    logger.info("Chat request: %s", request.message[:100])

    try:
        # Step 1: LLM planning
        tool_list_text = tool_registry.get_tool_list_text()
        plan = await llm_planner.plan(request.message, tool_list_text)
        logger.info("LLM plan: direct=%s, tools=%d",
                     plan.direct_response is not None, len(plan.tool_calls))

        # Step 2: Decide execution path
        if _is_fast_path(plan):
            # ── Fast path: execute synchronously ──
            result = await executor.execute_plan(plan)
            return ChatResponse(
                message=result["message"],
                tool_calls=plan.tool_calls,
            )
        else:
            # ── Background path: enqueue and return task_id ──
            task_info = await task_queue.create_task(request.message, plan)
            tool_names = ", ".join(tc.tool for tc in plan.tool_calls)
            return ChatResponse(
                message=f"Task queued — running {tool_names}...",
                task_id=task_info.task_id,
                tool_calls=plan.tool_calls,
            )

    except Exception as e:
        logger.error("Chat error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal error: {e}")
