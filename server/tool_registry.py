"""
AntiAgent — Tool Registry.
Auto-discovers and registers all BaseTool subclasses from the tools/ package.
"""

from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from typing import Any

from server.logger import logger
from tools.base_tool import BaseTool


class ToolRegistry:
    """
    Discovers and holds all registered tools.

    Usage:
        registry = ToolRegistry()
        registry.discover()          # scans tools/ folder
        tool = registry.get("llm_reply")
        result = await tool.execute({...})
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    # ── Discovery ────────────────────────────────────────────

    def discover(self) -> None:
        """Scan the tools/ package and register all BaseTool subclasses."""
        tools_dir = Path(__file__).resolve().parent.parent / "tools"

        for finder, module_name, _ in pkgutil.iter_modules([str(tools_dir)]):
            if module_name.startswith("_") or module_name == "base_tool":
                continue

            full_name = f"tools.{module_name}"
            try:
                module = importlib.import_module(full_name)
            except Exception as e:
                logger.warning("Failed to import tool module %s: %s", full_name, e)
                continue

            # Find all BaseTool subclasses in the module
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type)
                    and issubclass(attr, BaseTool)
                    and attr is not BaseTool
                    and attr.name  # must have a name set
                ):
                    self.register(attr())

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        if tool.name in self._tools:
            logger.warning("Tool '%s' already registered, skipping duplicate", tool.name)
            return
        self._tools[tool.name] = tool
        logger.info("Registered tool: %s", tool.name)

    # ── Accessors ────────────────────────────────────────────

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name, or None if not found."""
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, Any]]:
        """Return metadata for all registered tools."""
        return [t.get_info() for t in self._tools.values()]

    def get_tool_list_text(self) -> str:
        """Format tool info as a readable string for the LLM system prompt."""
        lines = []
        for t in self._tools.values():
            lines.append(f"- **{t.name}**: {t.description}")
            if t.parameters_schema:
                params = t.parameters_schema.get("properties", {})
                for param_name, param_info in params.items():
                    required = param_name in t.parameters_schema.get("required", [])
                    req_str = " (required)" if required else " (optional)"
                    desc = param_info.get("description", "")
                    lines.append(f"    - {param_name}{req_str}: {desc}")
        return "\n".join(lines) if lines else "No tools available."

    @property
    def tool_names(self) -> list[str]:
        return list(self._tools.keys())
