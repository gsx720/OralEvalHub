"""本地演示用 Mock 模型：不调用外部 LLM，保证流水线可跑通。"""

from __future__ import annotations

import json
from .base import BaseModelProvider, ScoreResult


def _length_bucket(user: str) -> int:
    try:
        payload = json.loads(user or "{}")
        tr = payload.get("transcript") or {}
        length = sum(len(str(tr.get(k, "") or "")) for k in ("part1", "part2", "part3"))
    except Exception:
        length = len(user or "")
    if length < 80:
        return 0
    if length < 200:
        return 1
    return 2


class MockModel(BaseModelProvider):
    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        b = _length_bucket(user_prompt)
        a, b1, b2, c = (6 + b, 3 + b, 3 + b, 3 + max(0, b - 1))
        return ScoreResult(
            A={"score": a, "comment": "mock"},
            B1={"score": b1, "comment": "mock"},
            B2={"score": b2, "comment": "mock"},
            C={"score": c, "comment": "mock"},
            overall_score=a + b1 + b2 + c,
            overall_comment="mock evaluate",
        )

    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        bucket = _length_bucket(user)
        scores = {
            "A": 6 + bucket,
            "B1": 3 + bucket,
            "B2": 3 + bucket,
            "C": 3 + max(0, bucket - 1),
        }
        # 注意：Grader 模板里也有「证据」字样，必须先匹配 Critic / Grader，再匹配 Analyzer
        if "Critic" in system or "终审" in system or "跨维度" in system:
            overall = sum(scores.values())
            return json.dumps(
                {
                    "final_scores": {
                        "A": {"score": scores["A"], "comment": "语言基本通顺，词汇可再丰富。"},
                        "B1": {"score": scores["B1"], "comment": "对材料有描述，细节一般。"},
                        "B2": {"score": scores["B2"], "comment": "回答与主题相关。"},
                        "C": {"score": scores["C"], "comment": "互动尚可。"},
                    },
                    "overall_score": overall,
                    "overall_comment": f"（Mock）整体评分完成，总分 {overall}/30。",
                    "revision_notes": [],
                    "consistency_check": "各维度分数协调",
                },
                ensure_ascii=False,
            )

        if "Grader" in system or "单一维度" in system or "当前评分任务" in system:
            dim = "A"
            try:
                payload = json.loads(user or "{}")
                dim = str(payload.get("dimension") or dim)
            except Exception:
                for d in ("B1", "B2", "C", "A"):
                    if f"维度 **{d}**" in system:
                        dim = d
                        break
            score = scores.get(dim, 4)
            return json.dumps(
                {
                    "dimension": dim,
                    "score": score,
                    "comment": f"（Mock）维度 {dim} 评分",
                    "reasoning": f"基于 mock 文本长度分档={bucket}",
                    "evidence_cited": ["mock"],
                    "band_match": "中档",
                },
                ensure_ascii=False,
            )

        return json.dumps(
            {
                "A_evidence": {
                    "vocabulary_highlights": ["学习", "交流"],
                    "grammar_errors": [],
                    "grammar_highlights": ["我认为……"],
                    "fluency_note": "表达基本连贯",
                    "pronunciation_note": "无法判断",
                },
                "B1_evidence": {
                    "image_relevance": "中",
                    "detail_level": "一般",
                    "culture_link": "提到校园/学习文化",
                    "key_points": ["学生", "图书馆"],
                },
                "B2_evidence": {
                    "topic_relevance": "相关",
                    "answer_appropriateness": "恰当",
                    "depth": "有一定展开",
                    "notable_answers": ["坚持阅读"],
                },
                "C_evidence": {
                    "understanding": "能理解问题",
                    "interaction": "有互动意识",
                    "sustained_speech": "可维持对话",
                },
            },
            ensure_ascii=False,
        )
