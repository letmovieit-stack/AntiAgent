"""
AntiAgent Tool — File Operations.
Read, write, delete, copy, move, rename files within the sandboxed data directory.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from server.config import settings
from server.logger import logger
from server.models import ToolResult
from tools.base_tool import BaseTool


class FileOperationsTool(BaseTool):
    name = "file_operations"
    description = (
        "Perform file operations: read, write, delete, copy, move, rename. "
        "All paths are relative to the working directory."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["read", "write", "delete", "copy", "move", "rename", "list"],
                "description": "The file operation to perform",
            },
            "path": {
                "type": "string",
                "description": "File path (relative to working directory)",
            },
            "content": {
                "type": "string",
                "description": "Content to write (for 'write' action)",
            },
            "destination": {
                "type": "string",
                "description": "Destination path (for copy/move/rename)",
            },
        },
        "required": ["action", "path"],
    }

    def _resolve_safe(self, rel_path: str) -> Path | None:
        """
        Resolve a relative path to an absolute path within WORKING_DIR.
        Returns None if the path escapes the sandbox.
        """
        base = settings.WORKING_DIR.resolve()
        target = (base / rel_path).resolve()
        if not str(target).startswith(str(base)):
            return None
        return target

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        action = params.get("action", "")
        path_str = params.get("path", "")

        resolved = self._resolve_safe(path_str)
        if resolved is None:
            return ToolResult(
                success=False,
                message=f"Access denied: '{path_str}' is outside the working directory.",
            )

        try:
            if action == "read":
                return self._read(resolved)
            elif action == "write":
                return self._write(resolved, params.get("content", ""))
            elif action == "delete":
                return self._delete(resolved)
            elif action == "copy":
                return self._copy(resolved, params.get("destination", ""))
            elif action == "move":
                return self._move(resolved, params.get("destination", ""))
            elif action == "rename":
                return self._rename(resolved, params.get("destination", ""))
            elif action == "list":
                return self._list(resolved)
            else:
                return ToolResult(success=False, message=f"Unknown action: {action}")
        except Exception as e:
            logger.error("File operation error: %s", e, exc_info=True)
            return ToolResult(success=False, message=f"File operation error: {e}")

    # ── Action implementations ───────────────────────────────

    def _read(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(success=False, message=f"File not found: {path.name}")
        content = path.read_text(encoding="utf-8")
        return ToolResult(success=True, message=f"Read {len(content)} chars from {path.name}", data=content)

    def _write(self, path: Path, content: str) -> ToolResult:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        logger.info("Wrote %d chars to %s", len(content), path)
        return ToolResult(success=True, message=f"Wrote file: {path.name} ({len(content)} chars)")

    def _delete(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(success=False, message=f"File not found: {path.name}")
        path.unlink()
        logger.info("Deleted %s", path)
        return ToolResult(success=True, message=f"Deleted: {path.name}")

    def _copy(self, src: Path, dest_str: str) -> ToolResult:
        dest = self._resolve_safe(dest_str)
        if dest is None:
            return ToolResult(success=False, message="Destination path outside working directory.")
        if not src.exists():
            return ToolResult(success=False, message=f"Source not found: {src.name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dest))
        return ToolResult(success=True, message=f"Copied {src.name} → {dest.name}")

    def _move(self, src: Path, dest_str: str) -> ToolResult:
        dest = self._resolve_safe(dest_str)
        if dest is None:
            return ToolResult(success=False, message="Destination path outside working directory.")
        if not src.exists():
            return ToolResult(success=False, message=f"Source not found: {src.name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        return ToolResult(success=True, message=f"Moved {src.name} → {dest.name}")

    def _rename(self, src: Path, new_name: str) -> ToolResult:
        if not src.exists():
            return ToolResult(success=False, message=f"File not found: {src.name}")
        dest = src.parent / new_name
        src.rename(dest)
        return ToolResult(success=True, message=f"Renamed {src.name} → {new_name}")

    def _list(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(success=False, message=f"Directory not found: {path.name}")
        if not path.is_dir():
            return ToolResult(success=False, message=f"Not a directory: {path.name}")
        items = [f.name for f in sorted(path.iterdir())]
        return ToolResult(success=True, message=f"{len(items)} items in {path.name}", data=items)
