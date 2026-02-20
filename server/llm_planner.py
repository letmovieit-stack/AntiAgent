"""
AntiAgent Server — Ollama LLM Planner.
Sends user messages to Ollama and parses structured JSON action plans.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from server.config import settings
from server.logger import logger
from server.models import ActionPlan, ToolCall


# ── System prompt template ───────────────────────────────────
_SYSTEM_PROMPT_TEMPLATE = """\
You are AntiAgent, a private AI assistant running locally.
Your job is to understand the user's request and decide how to fullfil it.

## Available Tools
{tool_list}

## Rules
1. If the user's request can be answered directly WITHOUT any tool, respond with a JSON
   object containing ONLY a "direct_response" field.
2. If the user's request requires one or more tools, respond with a JSON object containing:
   - "thinking": your brief reasoning (1-2 sentences)
   - "tool_calls": an ordered list of {{"tool": "<name>", "params": {{...}}}}
3. ONLY use tools from the list above. Never invent tool names.
4. Always respond with valid JSON — no markdown, no extra text.
5. For file paths, always use paths relative to the working directory.

## Response Format Examples

Direct answer (no tool needed):
{{"direct_response": "The capital of France is Paris."}}

Tool call:
{{"thinking": "User wants to create a file.", "tool_calls": [{{"tool": "file_operations", "params": {{"action": "write", "path": "notes.txt", "content": "Hello world"}}}}]}}

Multiple tool calls:
{{"thinking": "User wants an email draft and a PPT outline.", "tool_calls": [{{"tool": "write_email", "params": {{"to": "alice@example.com", "subject": "Meeting", "body": "..."}}}}, {{"tool": "make_ppt_outline", "params": {{"topic": "AI trends"}}}}]}}
"""


class LLMPlanner:
    """Communicates with Ollama to produce structured action plans."""

    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT

    # ── Public API ───────────────────────────────────────────

    async def plan(self, user_message: str, tool_list_text: str) -> ActionPlan:
        """
        Send user message to Ollama and return a parsed ActionPlan.

        Args:
            user_message: The user's chat message.
            tool_list_text: Formatted string of available tools and their schemas.

        Returns:
            ActionPlan with either a direct_response or tool_calls.
        """
        system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(tool_list=tool_list_text)

        raw = await self._generate(system_prompt, user_message)
        return self._parse_plan(raw)

    async def generate_text(self, prompt: str, system: str = "") -> str:
        """Simple text generation without structured parsing (for tool use)."""
        return await self._generate(system or "You are a helpful assistant.", prompt)

    async def check_connection(self) -> bool:
        """Check if Ollama is reachable."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    # ── Private helpers ──────────────────────────────────────

    async def _generate(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama /api/generate and return the full response text."""
        payload = {
            "model": self.model,
            "prompt": user_prompt,
            "system": system_prompt,
            "stream": False,
            "options": {
                "temperature": 0.3,
                "num_predict": 2048,
            },
        }

        logger.debug("Ollama request: model=%s, prompt_len=%d", self.model, len(user_prompt))

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(f"{self.base_url}/api/generate", json=payload)
            r.raise_for_status()

        data = r.json()
        response_text = data.get("response", "")
        logger.debug("Ollama response length: %d chars", len(response_text))
        return response_text

    def _parse_plan(self, raw_response: str) -> ActionPlan:
        """Parse LLM output into an ActionPlan, with fallback handling."""
        # Try to extract JSON from the response (might be wrapped in markdown code blocks)
        json_str = self._extract_json(raw_response)

        try:
            data: dict[str, Any] = json.loads(json_str)
        except json.JSONDecodeError:
            # If we can't parse JSON, treat the whole response as a direct answer
            logger.warning("Failed to parse LLM response as JSON, using as direct response")
            return ActionPlan(direct_response=raw_response.strip())

        # Case 1: direct response
        if "direct_response" in data:
            return ActionPlan(direct_response=str(data["direct_response"]))

        # Case 2: tool calls
        tool_calls = []
        for tc in data.get("tool_calls", []):
            if isinstance(tc, dict) and "tool" in tc:
                tool_calls.append(ToolCall(tool=tc["tool"], params=tc.get("params", {})))

        if tool_calls:
            return ActionPlan(
                thinking=data.get("thinking", ""),
                tool_calls=tool_calls,
            )

        # Fallback: treat as direct response
        return ActionPlan(direct_response=raw_response.strip())

    @staticmethod
    def _extract_json(text: str) -> str:
        """Extract JSON from text that might be wrapped in ```json ... ``` blocks."""
        # Try to find a JSON code block
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", text, re.DOTALL)
        if match:
            return match.group(1).strip()

        # Try to find raw JSON object
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return match.group(0)

        return text.strip()
