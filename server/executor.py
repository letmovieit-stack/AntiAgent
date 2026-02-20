"""
AntiAgent — Plan Executor.
Validates action plans from the LLM and executes tool calls.
"""

from __future__ import annotations

from typing import Any

from server.logger import logger
from server.models import ActionPlan, ToolResult
from server.tool_registry import ToolRegistry


class Executor:
    """Validates and executes tool calls from an ActionPlan."""

    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    async def execute_plan(self, plan: ActionPlan) -> dict[str, Any]:
        """
        Execute an action plan and return the result.

        Returns:
            Dictionary with 'message', 'results', and 'errors' keys.
        """
        # Direct response — no tools needed
        if plan.direct_response:
            return {
                "message": plan.direct_response,
                "results": [],
                "errors": [],
            }

        # Validate all tool names before executing any
        errors = self._validate_plan(plan)
        if errors:
            return {
                "message": "Plan validation failed.",
                "results": [],
                "errors": errors,
            }

        # Execute tool calls sequentially
        results: list[dict[str, Any]] = []
        for tc in plan.tool_calls:
            tool = self.registry.get(tc.tool)
            if tool is None:
                # Shouldn't happen after validation, but be safe
                results.append({
                    "tool": tc.tool,
                    "success": False,
                    "message": f"Tool '{tc.tool}' not found.",
                })
                continue

            logger.info("Executing tool: %s with params: %s", tc.tool, tc.params)
            try:
                result: ToolResult = await tool.execute(tc.params)
                results.append({
                    "tool": tc.tool,
                    "success": result.success,
                    "message": result.message,
                    "data": result.data,
                })
            except Exception as e:
                logger.error("Tool '%s' raised exception: %s", tc.tool, e, exc_info=True)
                results.append({
                    "tool": tc.tool,
                    "success": False,
                    "message": f"Tool execution error: {e}",
                })

        # Summarise
        success_count = sum(1 for r in results if r["success"])
        message = f"Executed {success_count}/{len(results)} tool(s) successfully."

        # Use the last successful tool's message as the primary response
        for r in reversed(results):
            if r["success"] and r["message"]:
                message = r["message"]
                break

        return {
            "message": message,
            "results": results,
            "errors": [],
        }

    def _validate_plan(self, plan: ActionPlan) -> list[str]:
        """Validate tool names exist in the registry. Returns a list of error strings."""
        errors = []
        for tc in plan.tool_calls:
            if self.registry.get(tc.tool) is None:
                available = ", ".join(self.registry.tool_names)
                errors.append(
                    f"Unknown tool '{tc.tool}'. Available tools: {available}"
                )
        return errors
