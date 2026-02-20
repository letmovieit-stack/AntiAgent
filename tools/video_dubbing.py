"""
AntiAgent Tool — Video Dubbing.
Dubs video files from Chinese to English or Indonesian using the
video-lang-convert pipeline (Whisper + Argos Translate + Piper TTS).

Supports single file or batch folder processing.
Heavy dependencies (torch, demucs, faster-whisper) are lazy-loaded.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from server.config import settings
from server.logger import logger
from server.models import ToolResult
from tools.base_tool import BaseTool


class VideoDubbingTool(BaseTool):
    name = "video_dubbing"
    description = (
        "Dub a video from Chinese to English or Indonesian. "
        "Provide a video file path or a folder path to process all videos. "
        "Output goes to data/outputs/. Source files are moved to data/temp/ after success. "
        "WARNING: This is CPU-intensive — a 3-minute video may take 15-30 minutes."
    )
    is_long_running = True
    parameters_schema = {
        "type": "object",
        "properties": {
            "input_path": {
                "type": "string",
                "description": "Path to a video file or folder. Relative paths are resolved from data/.",
            },
            "target_language": {
                "type": "string",
                "description": "Target language: 'Indonesian' or 'English' (default: Indonesian)",
            },
            "whisper_model": {
                "type": "string",
                "description": "Whisper model size: 'small' or 'medium' (default: small, CPU recommended)",
            },
            "do_demucs": {
                "type": "boolean",
                "description": "Use Demucs to separate vocals before ASR (slower but cleaner, default: false)",
            },
            "keep_original_audio": {
                "type": "boolean",
                "description": "Keep original audio as second track in output (default: false)",
            },
        },
        "required": ["input_path"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        import asyncio

        input_path = params.get("input_path", "")
        target_language = params.get("target_language", "Indonesian")
        whisper_model = params.get("whisper_model", "small")
        do_demucs = params.get("do_demucs", False)
        keep_original = params.get("keep_original_audio", False)

        if not input_path:
            return ToolResult(success=False, message="No input_path provided.")

        # Resolve relative paths from data/
        resolved = Path(input_path)
        if not resolved.is_absolute():
            resolved = settings.WORKING_DIR / input_path

        if not resolved.exists():
            return ToolResult(success=False, message=f"Path not found: {resolved}")

        # Validate target language
        if target_language not in ("Indonesian", "English"):
            return ToolResult(
                success=False,
                message=f"Unsupported target language: {target_language}. Use 'Indonesian' or 'English'.",
            )

        # Check if pipeline_cli is importable (lazy dep check)
        pipeline_dir = settings.VIDEO_CONVERT_DIR
        if not (pipeline_dir / "pipeline_cli.py").exists():
            return ToolResult(
                success=False,
                message="pipeline_cli.py not found in video-lang-convert/.",
            )

        # Add video-lang-convert to sys.path temporarily
        sys_path_added = str(pipeline_dir)
        if sys_path_added not in sys.path:
            sys.path.insert(0, sys_path_added)

        output_dir = str(settings.OUTPUTS_DIR)
        temp_dir = str(settings.TEMP_DIR)

        # Progress tracking
        progress_lines: list[str] = []

        def progress_cb(stage: str, detail: str = ""):
            msg = f"[{stage}] {detail}"
            progress_lines.append(msg)
            logger.info("Dubbing progress: %s", msg)

        try:
            # Import here to lazy-load heavy deps
            from pipeline_cli import run_pipeline, run_batch

            if resolved.is_dir():
                # Batch mode
                logger.info("Dubbing batch: %s → %s", resolved, target_language)

                results = await asyncio.to_thread(
                    run_batch,
                    folder_path=str(resolved),
                    target_language=target_language,
                    whisper_model_size=whisper_model,
                    do_demucs=do_demucs,
                    translation_route="auto",
                    keep_original_audio=keep_original,
                    output_dir=output_dir,
                    temp_dir=temp_dir,
                    move_source_to=temp_dir,
                    progress_callback=progress_cb,
                )

                successes = sum(1 for r in results if r.get("success"))
                failures = len(results) - successes
                outputs = [r.get("output_video", "") for r in results if r.get("success")]

                return ToolResult(
                    success=failures == 0,
                    message=(
                        f"Batch dubbing complete: {successes} succeeded, {failures} failed.\n"
                        f"Output files in: {output_dir}\n"
                        + "\n".join(progress_lines[-10:])
                    ),
                    data={"results": results, "successes": successes, "failures": failures},
                )

            else:
                # Single file
                logger.info("Dubbing single: %s → %s", resolved.name, target_language)

                result = await asyncio.to_thread(
                    run_pipeline,
                    video_path=str(resolved),
                    target_language=target_language,
                    whisper_model_size=whisper_model,
                    do_demucs=do_demucs,
                    translation_route="auto",
                    keep_original_audio=keep_original,
                    output_dir=output_dir,
                    temp_dir=temp_dir,
                    progress_callback=progress_cb,
                )

                if result.get("success"):
                    # Auto-cleanup: move source to temp
                    import shutil
                    dest = Path(temp_dir) / resolved.name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(resolved), str(dest))
                    progress_cb("cleanup", f"Moved source to: {dest}")

                    out_video = result.get("output_video", "")
                    return ToolResult(
                        success=True,
                        message=(
                            f"Video dubbed successfully!\n"
                            f"Output: {out_video}\n"
                            f"Language: {result.get('detected_language', '?')} → {target_language}\n"
                            + "\n".join(progress_lines)
                        ),
                        data=result,
                    )
                else:
                    return ToolResult(
                        success=False,
                        message=f"Dubbing failed: {result.get('error', 'unknown')}\n" + "\n".join(progress_lines),
                    )

        except ImportError as e:
            return ToolResult(
                success=False,
                message=(
                    f"Dubbing dependencies not installed: {e}\n"
                    "Install with: pip install -r video-lang-convert/requirements.txt"
                ),
            )
        except Exception as e:
            logger.error("Video dubbing error: %s", e, exc_info=True)
            return ToolResult(
                success=False,
                message=f"Dubbing error: {e}\n" + "\n".join(progress_lines[-5:]),
            )
