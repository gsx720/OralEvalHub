"""LLM JSON 调用：短暂失败指数退避重试。"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from models.base import BaseModelProvider
from services.agents.json_utils import parse_json_object

log = logging.getLogger("oraleval.agent.retry")


async def chat_json_with_retry(
    model: BaseModelProvider,
    system: str,
    user: str,
    *,
    temperature: float = 0.2,
    max_tokens: int = 1800,
    attempts: int = 3,
) -> dict[str, Any]:
    last_err: Exception | None = None
    for i in range(max(1, attempts)):
        try:
            raw = await model.chat(
                system, user, temperature=temperature, response_format="json", max_tokens=max_tokens
            )
            if not raw or not str(raw).strip():
                raise ValueError("empty LLM response")
            data = parse_json_object(raw)
            if not isinstance(data, dict):
                raise ValueError("LLM JSON is not an object")
            return data
        except Exception as e:
            last_err = e
            log.warning("llm retry %s/%s failed: %s", i + 1, attempts, e)
            if i + 1 < attempts:
                await asyncio.sleep(0.4 * (2 ** i))
    raise last_err or RuntimeError("llm retry exhausted")
