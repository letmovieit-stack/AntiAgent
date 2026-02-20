"""
AntiAgent Tool — LLM Reply.
Direct response from Ollama without any tool execution.
"""

from __future__ import annotations

from typing import Any

from server.models import ToolResult
from tools.base_tool import BaseTool


class LLMReplyTool(BaseTool):
    name = "llm_reply"
    description = "Get a direct response from the AI for questions, explanations, writing, brainstorming, etc."
    parameters_schema = {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "The question or prompt to send to the AI",
            },
            "system_instruction": {
                "type": "string",
                "description": "Optional system instruction to guide the AI's response style",
            },
        },
        "required": ["prompt"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        from server.main import llm_planner

        prompt = params.get("prompt", "")
        system = params.get("system_instruction", "You are a helpful assistant. Respond clearly and concisely.")

        if not prompt:
            return ToolResult(success=False, message="No prompt provided.")

        try:
            response = await llm_planner.generate_text(prompt, system=system)
            return ToolResult(success=True, message=response.strip())
        except Exception as e:
            return ToolResult(success=False, message=f"LLM error: {e}")
