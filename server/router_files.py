"""
AntiAgent — Files Router.
Simple file listing endpoint for the working directory.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from server.config import settings

router = APIRouter(prefix="/api", tags=["files"])


@router.get("/files")
async def list_files(subdir: str = "") -> dict:
    """
    List files in the data directory (or a subdirectory).
    Returns file names and sizes. Only allows access within WORKING_DIR.
    """
    base = settings.WORKING_DIR
    target = (base / subdir).resolve()

    # Safety: ensure target is within working dir
    if not str(target).startswith(str(base.resolve())):
        return {"error": "Access denied: path outside working directory"}

    if not target.exists():
        return {"error": f"Directory not found: {subdir}"}

    files = []
    for item in sorted(target.iterdir()):
        entry = {
            "name": item.name,
            "is_dir": item.is_dir(),
        }
        if item.is_file():
            entry["size_bytes"] = item.stat().st_size
        files.append(entry)

    return {"path": subdir or ".", "files": files}
