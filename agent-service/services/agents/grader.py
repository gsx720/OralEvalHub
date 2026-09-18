"""Grader Agent：单维度打分。"""

from __future__ import annotations

import json
import os
from typing import Any

from models.base import BaseModelProvider
from services.agents._common import language_directive
from services.agents.llm_retry import chat_json_with_retry
from services.agents.score_normalize import clamp_dim_score
from services.rubric_service import get_dimension_meta, get_scoring_philosophy, get_key_rules

_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "agents", "grader_template.md")


class GraderAgent:
    def __init__(self) -> None:
        with open(_PROMPT_PATH, "r", encoding="utf-8") as f:
            self.template = f.read()

    async def grade(
        self,
        model: BaseModelProvider,
        dim: str,
        evidence: dict,
        transcript_parts: dict,
        lang: str = "zh",
        durations: dict = None,
        level: str = "",
    ) -> dict[str, Any]:
        meta = get_dimension_meta(dim)
        system = (
            self.template
            .replace("{{DIM}}", dim)
            .replace("{{DIMENSION}}", dim)
            .replace("{{DIM_NAME}}", str(meta.get("name", dim)))
            .replace("{{DIM_RANGE}}", str(meta.get("range", "0-6")))
            .replace("{{PHILOSOPHY}}", get_scoring_philosophy())
            .replace("{{KEY_RULES}}", get_key_rules())
            .replace("{{RUBRIC_BLOCK}}", json.dumps(meta, ensure_ascii=False))
            .replace("{{SCORING_GUIDE}}", "")
            .replace("{{COURSE_THEMES}}", "")
            .replace("{{FEW_SHOT_BLOCK}}", "（无）")
        )
        user = json.dumps(
            {
                "dimension": dim,
                "level": level or "",
                "lang": lang,
                "language_directive": language_directive(lang),
                "durations": durations or {},
                "evidence": evidence.get(f"{dim}_evidence", evidence),
                "transcript": transcript_parts,
            },
            ensure_ascii=False,
        )
        data = await chat_json_with_retry(
            model, system + "\n\n" + language_directive(lang), user, temperature=0.15, max_tokens=1800
        )
        if "score" not in data:
            raise ValueError(f"Grader {dim} 缺少 score")
        data["dimension"] = dim
        data["score"] = clamp_dim_score(dim, data.get("score"))
        data.setdefault("comment", "")
        return data
