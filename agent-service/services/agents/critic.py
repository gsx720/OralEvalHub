"""Critic Agent：跨维度终审。"""

from __future__ import annotations

import json
import os
from typing import Any

from models.base import BaseModelProvider
from services.agents._common import language_directive
from services.agents.llm_retry import chat_json_with_retry
from services.agents.score_normalize import clamp_dim_score
from services.rubric_service import get_scoring_philosophy, get_key_rules

_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "agents", "critic.md")


class CriticAgent:
    def __init__(self) -> None:
        with open(_PROMPT_PATH, "r", encoding="utf-8") as f:
            self.template = f.read()

    async def review(
        self,
        model: BaseModelProvider,
        dim_results: dict,
        transcript_parts: dict,
        image_desc: str = "",
        lang: str = "zh",
        level: str = "",
    ) -> dict[str, Any]:
        system = (
            self.template
            .replace("{{PHILOSOPHY}}", get_scoring_philosophy())
            .replace("{{KEY_RULES}}", get_key_rules())
            .replace("{{SCORING_GUIDE}}", "")
            .replace("{{JUDGE_PREFERENCES}}", "（无历史偏好，按规则校验）")
        )
        user = json.dumps(
            {
                "lang": lang,
                "language_directive": language_directive(lang),
                "level": level or "",
                "image_desc": image_desc or "",
                "dim_results": dim_results,
                "transcript": transcript_parts,
            },
            ensure_ascii=False,
        )
        data = await chat_json_with_retry(
            model, system + "\n\n" + language_directive(lang), user, temperature=0.1, max_tokens=2200
        )

        final_scores = data.get("final_scores") or {}
        output: dict[str, Any] = {}
        for dim in ("A", "B1", "B2", "C"):
            src = final_scores.get(dim) or dim_results.get(dim) or {}
            output[dim] = {
                "score": clamp_dim_score(dim, src.get("score", dim_results.get(dim, {}).get("score", 0))),
                "comment": src.get("comment", dim_results.get(dim, {}).get("comment", "")),
                "reasoning": dim_results.get(dim, {}).get("reasoning", ""),
                "evidence_cited": dim_results.get(dim, {}).get("evidence_cited", []),
                "band_match": dim_results.get(dim, {}).get("band_match", ""),
            }
        output["overall_score"] = int(
            data.get("overall_score")
            or sum(output[d]["score"] for d in ("A", "B1", "B2", "C"))
        )
        output["overall_comment"] = data.get("overall_comment", "")
        output["revision_notes"] = data.get("revision_notes") or []
        output["consistency_check"] = data.get("consistency_check", "")
        return output
