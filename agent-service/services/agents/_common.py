"""对齐桌面项目 services.agents._common：语言指令 + JSON 解析入口。"""

from __future__ import annotations

from services.agents.json_utils import parse_json_object


def language_directive(lang: str = "zh") -> str:
    """要求模型用指定语言写评语/推理（桌面项目同款约定）。"""
    if (lang or "zh").lower().startswith("en"):
        return (
            "Write all comments, reasoning, and overall_comment in clear English. "
            "Keep JSON keys unchanged."
        )
    return (
        "请用简洁、专业的中文撰写 comment、reasoning、overall_comment 等自然语言字段；"
        "JSON 字段名保持英文不变。"
    )


def parse_json_response(text: str) -> dict:
    """兼容桌面项目命名。"""
    return parse_json_object(text)
