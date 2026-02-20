# ⚡ AntiAgent

**Private local AI Agent automation server (Windows based)** — chat with an LLM to control your computer, automate workflows, and process media. Everything runs on your own hardware, nothing leaves your network.

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?logo=python" />
  <img src="https://img.shields.io/badge/FastAPI-0.104+-green?logo=fastapi" />
  <img src="https://img.shields.io/badge/Ollama-qwen3%3A8b-orange" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010/11-lightgrey?logo=windows" />
</p>

---

## 🎯 What It Does

Type a natural language command → the LLM plans which tools to use → tools execute in the background → results appear in the chat.

```
You: "Convert all videos in downloads to Indonesian"
AntiAgent: Task queued — running video_dubbing...
           ✅ Processing 1/2: lecture.mp4 — stage: TTS
           ✅ Processing 2/2: cooking.mp4 — stage: Mux
           Completed: 2 videos dubbed, originals moved to temp
```

---

## 🏗️ Architecture

```mermaid
flowchart TB
    subgraph Client
        UI["Web Chat UI<br/>(HTML/JS/CSS)"]
        Phone["📱 Mobile<br/>(remote via Tailscale)"]
    end

    subgraph Server["FastAPI Server :8000"]
        Chat["/api/chat"]
        LLM["LLM Planner<br/>(Ollama)"]
        TQ["Task Queue<br/>(SQLite)"]
        Worker["Background<br/>Worker"]
        TR["Tool Registry<br/>(auto-discover)"]
    end

    subgraph Tools["8 Registered Tools"]
        T1["file_operations"]
        T2["llm_reply"]
        T3["write_email"]
        T4["make_ppt_outline"]
        T5["run_script"]
        T6["web_search"]
        T7["video_search_download"]
        T8["video_dubbing"]
    end

    subgraph External
        Ollama["Ollama<br/>qwen3:8b"]
        PW["Playwright<br/>Chromium"]
        YT["yt-dlp"]
        Piper["Piper TTS"]
        Whisper["faster-whisper"]
    end

    UI --> Chat
    Phone --> Chat
    Chat --> LLM
    LLM --> Ollama
    LLM -->|fast path| T2
    LLM -->|slow path| TQ
    TQ --> Worker
    Worker --> TR
    TR --> Tools

    T6 --> PW
    T7 --> YT
    T8 --> Whisper
    T8 --> Piper
```

### Two-Path Dispatch

| Path | When | Example |
|------|------|---------|
| **Fast** (synchronous) | Direct answers or `llm_reply` only | *"What is the capital of France?"* |
| **Slow** (background queue) | Any tool call | *"Search for Python tutorials"* |

---

## 🛠️ Tool Catalog

| Tool | Description | Example Command |
|------|-------------|-----------------|
| `file_operations` | Read, write, list, delete files in `data/` | *"Create a file called notes.txt with today's agenda"* |
| `llm_reply` | Direct LLM conversation | *"Explain quantum computing in simple terms"* |
| `write_email` | Draft email to `.eml` file | *"Write an email to alice@example.com about the meeting"* |
| `make_ppt_outline` | Generate PowerPoint outline (Markdown) | *"Create a PPT outline about AI trends in 2026"* |
| `run_script` | Execute Python/Batch scripts | *"Run a script that lists all large files"* |
| `web_search` | Search the web via DuckDuckGo (Playwright) | *"Search for the latest FastAPI release"* |
| `video_search_download` | Download videos via yt-dlp + Playwright | *"Download this video: https://..."* |
| `video_dubbing` | Dub videos to another language (batch) | *"Convert all videos in downloads to Indonesian"* |

### Video Dubbing Pipeline

The `video_dubbing` tool wraps a 6-stage pipeline:

```
Extract Audio → Whisper ASR → ArgosTranslate → Piper TTS → FFmpeg Mux → Output
```

- **Batch mode:** process entire folders with auto-cleanup (source → `data/temp/`)
- **CPU-only:** no GPU required (a 3-min video takes ~8 min on CPU)
- **Progress reporting:** per-video + per-stage status in the task queue

---

## 📦 Quick Start

### Prerequisites

| Software | Purpose | Install |
|----------|---------|---------|
| **Python 3.12** | Runtime | [Miniconda](https://docs.conda.io/en/latest/miniconda.html) |
| **Ollama** | Local LLM | [ollama.com/download](https://ollama.com/download) |
| **FFmpeg** | Video processing | `winget install ffmpeg` or [ffmpeg.org](https://ffmpeg.org) |
| **Tailscale** *(optional)* | Remote access | [tailscale.com](https://tailscale.com) |

### 1. Clone & Setup

```powershell
git clone https://github.com/your-org/AntiAgent.git
cd AntiAgent

# Create Python 3.12 conda environment
conda create -p ./venv-conda python=3.12 -y
conda activate ./venv-conda

# Or use venv directly (if Python 3.12 is installed)
python -m venv venv
venv\Scripts\activate
```

### 2. Install Dependencies

```powershell
# Core server
pip install -r requirements.txt

# Playwright browser (for web_search + video_search_download)
playwright install chromium

# Video dubbing (optional — only needed for video_dubbing tool)
pip install ffmpeg-python srt pydub faster-whisper argostranslate torch
```

### 3. Configure

```powershell
copy .env.example .env
# Edit .env with your paths and preferences
```

### 4. Pull LLM Model

```powershell
ollama pull qwen3:8b
```

### 5. Run

```powershell
# Option A: Direct
venv\Scripts\python -m uvicorn server.main:app --host 0.0.0.0 --port 8000

# Option B: Batch file
run.bat
```

Open **http://localhost:8000** in your browser.

---

## 📁 Project Structure

```
AntiAgent/
├── server/                  # FastAPI application
│   ├── main.py              # App entry point, lifecycle, background worker
│   ├── config.py            # Environment config (from .env)
│   ├── models.py            # Pydantic request/response schemas
│   ├── llm_planner.py       # Ollama integration, prompt → ActionPlan
│   ├── executor.py          # Validates + executes tool calls
│   ├── task_queue.py        # SQLite-backed async task queue
│   ├── tool_registry.py     # Auto-discovers tools in tools/
│   ├── browser_manager.py   # Playwright singleton with auto-reconnect
│   ├── logger.py            # Logging setup
│   ├── router_chat.py       # POST /api/chat
│   ├── router_tools.py      # GET /api/tools
│   ├── router_tasks.py      # GET/DELETE /api/tasks
│   └── router_files.py      # GET /api/files
│
├── tools/                   # Auto-discovered tool plugins
│   ├── base_tool.py         # Abstract base class
│   ├── file_operations.py   # File read/write/list/delete
│   ├── llm_reply.py         # Direct LLM response
│   ├── write_email.py       # Email drafting (.eml)
│   ├── make_ppt_outline.py  # PPT outline generation
│   ├── run_script.py        # Python/Batch script execution
│   ├── web_search.py        # DuckDuckGo search (Playwright)
│   ├── video_search_download.py  # yt-dlp + Playwright
│   └── video_dubbing.py     # Video dubbing (batch)
│
├── web/                     # Static chat UI (served by FastAPI)
│   ├── index.html
│   ├── style.css
│   └── app.js
│
├── video-lang-convert/      # Video dubbing engine
│   ├── app.py               # Original Gradio UI (standalone)
│   ├── pipeline_cli.py      # Headless CLI pipeline (used by server)
│   ├── piper/               # Piper TTS binary
│   └── voices/              # Voice models (.onnx)
│
├── data/                    # Working directory
│   ├── downloads/           # Downloaded videos
│   ├── outputs/             # Tool outputs (emails, PPTs, dubbed videos)
│   ├── scripts/             # User scripts
│   ├── temp/                # Auto-cleanup destination
│   └── tasks.db             # Task queue database
│
├── logs/                    # Server logs
├── .env                     # Configuration (not committed)
├── .env.example             # Configuration template
├── requirements.txt         # Python dependencies
├── run.bat                  # Windows launcher
└── run_service.bat          # Windows auto-start launcher
```

---

## 🔌 API Reference

All endpoints are prefixed with `/api`.

### Chat

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/chat` | Send a message, receive a response or task ID |

**Request:**
```json
{ "message": "Search for Python tutorials" }
```

**Response (fast path):**
```json
{ "message": "The capital of France is Paris.", "task_id": null, "tool_calls": [] }
```

**Response (background task):**
```json
{
  "message": "Task queued — running web_search...",
  "task_id": "a1b2c3d4e5f6",
  "tool_calls": [{"tool": "web_search", "params": {"query": "Python tutorials"}}]
}
```

### Tasks

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/tasks` | List all tasks (newest first, max 50) |
| `GET` | `/api/tasks/{id}` | Get task status + result |
| `DELETE` | `/api/tasks/{id}` | Delete/cancel a task |

### Tools

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/tools` | List registered tools with schemas |

### Files

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/files?subdir=downloads` | List files in `data/` |

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Server status, Ollama connectivity, uptime |

---

## ⚙️ Configuration

All settings are loaded from `.env` via `server/config.py`.

| Variable | Default | Description |
|----------|---------|-------------|
| `HOST` | `0.0.0.0` | Server bind address |
| `PORT` | `8000` | Server port |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API endpoint |
| `OLLAMA_MODEL` | `qwen3:8b` | LLM model name |
| `OLLAMA_TIMEOUT` | `120` | LLM request timeout (seconds) |
| `WORKING_DIR` | `data/` | Base directory for file operations |
| `DOWNLOADS_DIR` | `data/downloads/` | Video download destination |
| `OUTPUTS_DIR` | `data/outputs/` | Tool output destination |
| `TEMP_DIR` | `data/temp/` | Auto-cleanup destination |
| `BROWSER_HEADLESS` | `false` | Run Playwright in headless mode |
| `BROWSER_PROFILE_DIR` | `data/browser_profile/` | Persistent browser profile |
| `WHISPER_MODEL` | `small` | Whisper model size (`small`, `medium`) |
| `WHISPER_DEVICE` | `cpu` | Whisper device (`cpu`, `cuda`) |
| `API_KEY` | *(none)* | Optional Bearer token auth |

---

## 📱 Remote Access (Tailscale)

AntiAgent is designed for remote access from your phone or other devices.

1. Install [Tailscale](https://tailscale.com) on both the server and your device
2. The server binds to `0.0.0.0:8000` (all interfaces)
3. Access via `http://<tailscale-ip>:8000` from any device on your tailnet

The chat UI is fully responsive and works on mobile screens.

---

## 🔧 Creating Custom Tools

Tools are auto-discovered from the `tools/` directory. Create a new `.py` file:

```python
# tools/my_tool.py
from typing import Any
from tools.base_tool import BaseTool
from server.models import ToolResult

class MyTool(BaseTool):
    name = "my_tool"
    description = "Describe what this tool does for the LLM"
    parameters_schema = {
        "type": "object",
        "properties": {
            "param1": {"type": "string", "description": "What this param does"},
        },
        "required": ["param1"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        result = do_something(params["param1"])
        return ToolResult(success=True, message=f"Done: {result}")
```

Restart the server — the tool will be registered automatically.

---

## 📝 Development Sprint History

| Sprint | Focus | Status |
|--------|-------|--------|
| 0 | Environment setup (Python, Ollama, Tailscale) | ✅ |
| 1 | FastAPI server + static chat UI | ✅ |
| 2 | Tool interface + registry + auto-discovery | ✅ |
| 3 | Task queue (SQLite) + remote access + Windows auto-start | ✅ |
| 4 | Email, PPT outline, script execution tools | ✅ |
| 5 | Browser automation (Playwright) + video download (yt-dlp) | ✅ |
| 6 | Video dubbing pipeline (batch CLI, 6-stage) | ✅ |
| 7 | Polish + extensions | 🔄 In progress |
More tools are being added.

---

## 📄 License

Private project. Not open-sourced.
