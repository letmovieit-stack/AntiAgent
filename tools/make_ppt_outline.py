"""
AntiAgent Tool — Make PPT Outline.
Generates a structured PowerPoint outline using the LLM and saves it as JSON.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from server.config import settings
from server.models import ToolResult
from tools.base_tool import BaseTool


class MakePPTOutlineTool(BaseTool):
    name = "make_ppt_outline"
    description = (
        "Generate a structured PowerPoint presentation outline. "
        "Provide a topic and optional details. Saves a JSON file with title, slides, and bullet points."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "description": "The topic or title for the presentation",
            },
            "num_slides": {
                "type": "integer",
                "description": "Number of slides to generate (default: 6)",
            },
            "details": {
                "type": "string",
                "description": "Additional instructions or key points to cover",
            },
        },
        "required": ["topic"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        from server.main import llm_planner

        topic = params.get("topic", "")
        num_slides = params.get("num_slides", 6)
        details = params.get("details", "")

        if not topic:
            return ToolResult(success=False, message="A 'topic' is required.")

        # Ask LLM to produce structured JSON outline
        system = (
            "You are a presentation designer. Output ONLY valid JSON with this exact structure:\n"
            '{"title": "...", "slides": [{"title": "...", "bullets": ["...", "..."]}]}\n'
            "No markdown, no explanation — just the JSON object."
        )
        prompt = (
            f"Create a {num_slides}-slide PowerPoint outline about: {topic}\n"
            f"{f'Additional details: {details}' if details else ''}\n"
            f"Include a title slide and {num_slides - 1} content slides with 3-4 bullet points each."
        )

        try:
            raw = await llm_planner.generate_text(prompt, system=system)
            raw = raw.strip()
        except Exception as e:
            return ToolResult(success=False, message=f"LLM error: {e}")

        # Try to parse JSON from the response
        outline = self._parse_outline(raw, topic)

        # Save to data/ppt/
        safe_topic = re.sub(r'[^\w\s-]', '', topic)[:40].strip().replace(' ', '_')
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{safe_topic}.json"
        filepath = settings.WORKING_DIR / "ppt" / filename

        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(json.dumps(outline, indent=2, ensure_ascii=False), encoding="utf-8")

        slide_count = len(outline.get("slides", []))
        return ToolResult(
            success=True,
            message=f"PPT outline saved: ppt/{filename} ({slide_count} slides)",
            data={"path": str(filepath), "outline": outline},
        )

    @staticmethod
    def _parse_outline(raw: str, fallback_title: str) -> dict:
        """Extract JSON from LLM response with fallback."""
        # Try to find JSON in code blocks or raw
        json_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(1)
        else:
            obj_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if obj_match:
                raw = obj_match.group(0)

        try:
            data = json.loads(raw)
            if "title" in data and "slides" in data:
                return data
        except json.JSONDecodeError:
            pass

        # Fallback: return raw text as a single-slide outline
        return {
            "title": fallback_title,
            "slides": [{"title": "Content", "bullets": [raw[:200]]}],
        }
