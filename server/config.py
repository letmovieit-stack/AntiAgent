"""
AntiAgent Server Configuration.
Loads settings from .env file and provides typed access.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / ".env")


class Settings:
    """Central configuration loaded from environment variables."""

    # --- Server ---
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    WORKERS: int = int(os.getenv("WORKERS", "1"))

    # --- Ollama ---
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    OLLAMA_TIMEOUT: int = int(os.getenv("OLLAMA_TIMEOUT", "120"))

    # --- Paths ---
    PROJECT_ROOT: Path = _project_root
    WORKING_DIR: Path = Path(os.getenv("WORKING_DIR", str(_project_root / "data")))
    SCRIPTS_DIR: Path = Path(os.getenv("SCRIPTS_DIR", str(_project_root / "data" / "scripts")))
    OUTPUTS_DIR: Path = Path(os.getenv("OUTPUTS_DIR", str(_project_root / "data" / "outputs")))
    DOWNLOADS_DIR: Path = Path(os.getenv("DOWNLOADS_DIR", str(_project_root / "data" / "downloads")))
    TEMP_DIR: Path = Path(os.getenv("TEMP_DIR", str(_project_root / "data" / "temp")))
    LOGS_DIR: Path = Path(os.getenv("LOGS_DIR", str(_project_root / "logs")))
    VIDEO_CONVERT_DIR: Path = Path(os.getenv("VIDEO_CONVERT_DIR", str(_project_root / "video-lang-convert")))

    # --- Security ---
    API_KEY: str | None = os.getenv("API_KEY", None)

    # --- Browser ---
    BROWSER_HEADLESS: bool = os.getenv("BROWSER_HEADLESS", "false").lower() == "true"
    BROWSER_PROFILE_DIR: Path = Path(os.getenv("BROWSER_PROFILE_DIR", str(_project_root / "data" / "browser_profile")))

    # --- Video Dubbing ---
    WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "small")
    WHISPER_DEVICE: str = os.getenv("WHISPER_DEVICE", "cpu")

    # --- Task Queue ---
    TASK_DB_PATH: Path = Path(os.getenv("TASK_DB_PATH", str(_project_root / "data" / "tasks.db")))
    TASK_CLEANUP_DAYS: int = int(os.getenv("TASK_CLEANUP_DAYS", "30"))

    @classmethod
    def ensure_directories(cls) -> None:
        """Create all required directories if they don't exist."""
        for d in [
            cls.WORKING_DIR,
            cls.SCRIPTS_DIR,
            cls.OUTPUTS_DIR,
            cls.DOWNLOADS_DIR,
            cls.TEMP_DIR,
            cls.LOGS_DIR,
            cls.WORKING_DIR / "emails",
            cls.WORKING_DIR / "ppt",
        ]:
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
