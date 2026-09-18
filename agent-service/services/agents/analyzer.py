"""Analyzer Agent：只提取评分证据，不打分。"""

from __future__ import annotations

import json
import os
from typing import Any

from models.base import BaseModelProvider
from services.agents._common import language_directive
from services.agents.llm_retry import chat_json_with_retry

_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "agents", "analyzer.md")


class AnalyzerAgent:
    def __init__(self) -> None:
        with open(_PROMPT_PATH, "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

    async def extract(
        self,
        model: BaseModelProvider,
        transcript_parts: dict,
        image_desc: str = "",
        lang: str = "zh",
    ) -> dict[str, Any]:
        user = json.dumps(
            {
                "lang": lang,
                "language_directive": language_directive(lang),
                "image_desc": image_desc or "",
                "transcript": {
                    "part1": transcript_parts.get("part1", ""),
                    "part2": transcript_parts.get("part2", ""),
                    "part3": transcript_parts.get("part3", ""),
                },
            },
            ensure_ascii=False,
        )
        system = self.system_prompt + "\n\n" + language_directive(lang)
        data = await chat_json_with_retry(
            model, system, user, temperature=0.1, max_tokens=2500
        )
        if not isinstance(data, dict):
            raise ValueError("Analyzer 未返回 JSON 对象")
        return data
