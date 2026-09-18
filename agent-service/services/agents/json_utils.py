"""从 LLM 原始输出中鲁棒提取 JSON 对象（对齐桌面项目排障经验）。"""

from __future__ import annotations

import json
import re
from typing import Any


def parse_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("empty json text")

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)

    # 直接解析
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        raise ValueError("json root is not object")
    except json.JSONDecodeError:
        pass

    # 截取第一个 {...} 块再解析
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        snippet = text[start : end + 1]
        try:
            data = json.loads(snippet)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            # 去掉尾逗号再试
            cleaned = re.sub(r",\s*([}\]])", r"\1", snippet)
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return data

    raise ValueError("unable to parse json object from LLM output")
