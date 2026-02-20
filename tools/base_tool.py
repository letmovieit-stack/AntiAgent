"""
AntiAgent — Base Tool Interface.
All tools must subclass BaseTool and implement execute().
Drop a new file into tools/ and it will be auto-registered.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from server.models import ToolResult


class BaseTool(ABC):
    """
    Abstract base class for all AntiAgent tools.

    To create a new tool:
        1. Create a file in tools/, e.g. tools/my_tool.py
        2. Subclass BaseTool
        3. Set name, description, parameters_schema
        4. Implement execute()
        5. Done — auto-registered on server startup
    """

    # Subclasses MUST override these
    name: str = ""
    description: str = ""
    parameters_schema: dict[str, Any] = {}

    # If True, this tool runs as a background task (for long-running jobs)
    is_long_running: bool = False

    @abstractmethod
    async def execute(self, params: dict[str, Any]) -> ToolResult:
        """
        Execute the tool with the given parameters.

        Args:
            params: Dictionary of parameters matching parameters_schema.

        Returns:
            ToolResult with success status, message, and optional data.
        """
        ...

    def get_info(self) -> dict[str, Any]:
        """Return tool metadata for the LLM system prompt and /api/tools."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters_schema,
        }
