"""
AntiAgent Tool — Run Script.
Execute .py or .bat scripts ONLY from the whitelisted data/scripts/ folder.
Captures stdout/stderr with timeout enforcement.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from server.config import settings
from server.logger import logger
from server.models import ToolResult
from tools.base_tool import BaseTool


class RunScriptTool(BaseTool):
    name = "run_script"
    description = (
        "Execute a Python (.py) or batch (.bat) script from the scripts folder. "
        "Only scripts in the designated scripts directory can be run. "
        "Returns stdout and stderr output."
    )
    is_long_running = True
    parameters_schema = {
        "type": "object",
        "properties": {
            "script": {
                "type": "string",
                "description": "Script filename (e.g., 'hello.py' or 'backup.bat'). Must be in the scripts folder.",
            },
            "args": {
                "type": "string",
                "description": "Optional command-line arguments to pass to the script",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds (default: 60, max: 300)",
            },
        },
        "required": ["script"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        script_name = params.get("script", "")
        args_str = params.get("args", "")
        timeout = min(params.get("timeout", 60), 300)

        if not script_name:
            return ToolResult(success=False, message="No script name provided.")

        # Security: only allow .py and .bat files
        ext = Path(script_name).suffix.lower()
        if ext not in (".py", ".bat"):
            return ToolResult(
                success=False,
                message=f"Only .py and .bat scripts are allowed (got: {ext})",
            )

        # Security: resolve path and ensure it's within SCRIPTS_DIR
        scripts_dir = settings.SCRIPTS_DIR.resolve()
        script_path = (scripts_dir / script_name).resolve()

        if not str(script_path).startswith(str(scripts_dir)):
            return ToolResult(
                success=False,
                message="Path traversal detected — script must be in the scripts folder.",
            )

        if not script_path.exists():
            # List available scripts for helpful error
            available = [f.name for f in scripts_dir.glob("*") if f.suffix in (".py", ".bat")]
            return ToolResult(
                success=False,
                message=f"Script not found: {script_name}. Available: {', '.join(available) or 'none'}",
            )

        # Build command
        if ext == ".py":
            cmd = [str(settings.PROJECT_ROOT / "venv" / "Scripts" / "python.exe"), str(script_path)]
        else:
            cmd = ["cmd", "/c", str(script_path)]

        if args_str:
            cmd.extend(args_str.split())

        logger.info("Running script: %s (timeout=%ds)", script_path.name, timeout)

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(scripts_dir),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)

            stdout_text = stdout.decode("utf-8", errors="replace").strip()
            stderr_text = stderr.decode("utf-8", errors="replace").strip()

            if proc.returncode == 0:
                output = stdout_text or "(no output)"
                if stderr_text:
                    output += f"\n\n[stderr]\n{stderr_text}"
                return ToolResult(
                    success=True,
                    message=f"Script '{script_name}' completed successfully:\n{output}",
                    data={"returncode": 0, "stdout": stdout_text, "stderr": stderr_text},
                )
            else:
                return ToolResult(
                    success=False,
                    message=f"Script '{script_name}' failed (exit code {proc.returncode}):\n{stderr_text or stdout_text}",
                    data={"returncode": proc.returncode, "stdout": stdout_text, "stderr": stderr_text},
                )

        except asyncio.TimeoutError:
            proc.kill()
            return ToolResult(success=False, message=f"Script timed out after {timeout}s.")
        except Exception as e:
            return ToolResult(success=False, message=f"Script execution error: {e}")
