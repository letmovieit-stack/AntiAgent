"""
AntiAgent Tool — Write Email.
Generates an email draft using the LLM and saves it as a text file.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from server.config import settings
from server.models import ToolResult
from tools.base_tool import BaseTool


class WriteEmailTool(BaseTool):
    name = "write_email"
    description = (
        "Draft a professional email. Provide recipient, subject, and key points. "
        "The AI will compose the full email and save it to the emails folder."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "description": "Recipient email address",
            },
            "subject": {
                "type": "string",
                "description": "Email subject line",
            },
            "key_points": {
                "type": "string",
                "description": "Key points or instructions for the email body",
            },
            "tone": {
                "type": "string",
                "description": "Tone of the email: formal, friendly, casual, urgent (default: formal)",
            },
        },
        "required": ["to", "subject", "key_points"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        from server.main import llm_planner

        to = params.get("to", "")
        subject = params.get("subject", "")
        key_points = params.get("key_points", "")
        tone = params.get("tone", "formal")

        if not to or not subject:
            return ToolResult(success=False, message="Both 'to' and 'subject' are required.")

        # Ask LLM to compose the email
        system = (
            f"You are an email writing assistant. Write a {tone} email. "
            "Output ONLY the email body text — no subject line, no headers, no markdown. "
            "Start directly with the greeting."
        )
        prompt = (
            f"Write an email to {to} about: {subject}\n"
            f"Key points to cover: {key_points}\n"
            f"Tone: {tone}"
        )

        try:
            body = await llm_planner.generate_text(prompt, system=system)
            body = body.strip()
        except Exception as e:
            return ToolResult(success=False, message=f"LLM error: {e}")

        # Compose full email text
        email_text = (
            f"To: {to}\n"
            f"Subject: {subject}\n"
            f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            f"\n{body}\n"
        )

        # Save to data/emails/
        safe_subject = re.sub(r'[^\w\s-]', '', subject)[:40].strip().replace(' ', '_')
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{safe_subject}.txt"
        filepath = settings.WORKING_DIR / "emails" / filename

        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(email_text, encoding="utf-8")

        return ToolResult(
            success=True,
            message=f"Email draft saved: emails/{filename}",
            data={"path": str(filepath), "to": to, "subject": subject},
        )
