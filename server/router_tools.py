"""
AntiAgent — Tools Router.
Lists all registered tools and their schemas.
"""

from __future__ import annotations

from fastapi import APIRouter

from server.models import ToolInfo

router = APIRouter(prefix="/api", tags=["tools"])


def _get_registry():
    from server.main import tool_registry
    return tool_registry


@router.get("/tools", response_model=list[ToolInfo])
async def list_tools() -> list[ToolInfo]:
    """Return metadata for all registered tools."""
    registry = _get_registry()
    return [
        ToolInfo(
            name=t["name"],
            description=t["description"],
            parameters_schema=t["parameters"],
        )
        for t in registry.list_tools()
    ]
