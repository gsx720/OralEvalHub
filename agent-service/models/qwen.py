import json
import asyncio
import logging
import dashscope
from .base import BaseModelProvider, ScoreResult

_log = logging.getLogger(__name__)


class QwenModel(BaseModelProvider):
    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        dashscope.api_key = self.api_key
        # 重试机制：仅对 SSL/连接类偶发错误重试（评估 prompt 较大，网络抖动常见）
        retryable_keywords = ("ssl", "eof", "connection", "timeout", "max retries", "connectionpool")
        last_err = None
        for attempt in range(3):
            try:
                # dashscope.Generation.call 是同步方法，需在线程中运行
                response = await asyncio.to_thread(
                    dashscope.Generation.call,
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    result_format="message",
                    temperature=0.1,
                )
                if response.status_code != 200:
                    raise RuntimeError(f"Qwen API 错误: {response.code} - {response.message}")
                content = response.output.choices[0].message.content
                json_str = self._extract_json(content)
                data = json.loads(json_str)
                return ScoreResult(**data)
            except Exception as e:
                last_err = e
                err_str = str(e).lower()
                # 仅对网络/SSL 类偶发错误重试，业务错误（如 key 无效、JSON 解析失败）直接抛出
                if any(k in err_str for k in retryable_keywords) and attempt < 2:
                    _log.warning(f"qwen-eval 第 {attempt+1} 次调用失败（{type(e).__name__}），{1.5*(attempt+1):.1f}s 后重试: {e}")
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise
        raise last_err

    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        """通用对话接口（多智能体流水线使用）"""
        dashscope.api_key = self.api_key
        retryable_keywords = ("ssl", "eof", "connection", "timeout", "max retries", "connectionpool")
        last_err = None
        for attempt in range(3):
            try:
                kwargs = {
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "result_format": "message",
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                # 千问支持通过 input_parameters 约束 JSON 输出
                if response_format == "json":
                    kwargs["response_format"] = {"type": "json_object"}
                response = await asyncio.to_thread(dashscope.Generation.call, **kwargs)
                if response.status_code != 200:
                    raise RuntimeError(f"Qwen API 错误: {response.code} - {response.message}")
                return response.output.choices[0].message.content.strip()
            except Exception as e:
                last_err = e
                err_str = str(e).lower()
                if any(k in err_str for k in retryable_keywords) and attempt < 2:
                    _log.warning(f"qwen-chat 第 {attempt+1} 次调用失败（{type(e).__name__}），{1.5*(attempt+1):.1f}s 后重试: {e}")
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                # JSON 约束参数不被支持时降级重试一次
                if "response_format" in kwargs and attempt < 2:
                    kwargs.pop("response_format", None)
                    continue
                raise
        raise last_err

    @staticmethod
    def _extract_json(text: str) -> str:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return text[start:end]
        return text
