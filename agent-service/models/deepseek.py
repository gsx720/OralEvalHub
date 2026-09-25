import json
from openai import AsyncOpenAI
from .base import BaseModelProvider, ScoreResult


class DeepSeekModel(BaseModelProvider):
    """DeepSeek 模型（OpenAI 兼容 API，base_url 指向 DeepSeek 开放平台）"""

    BASE_URL = "https://api.deepseek.com"

    def _client(self) -> AsyncOpenAI:
        return AsyncOpenAI(api_key=self.api_key, base_url=self.BASE_URL)

    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        client = self._client()
        response = await client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        data = json.loads(self._extract_json(content))
        return ScoreResult(**data)

    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        """通用对话接口（多智能体流水线使用）"""
        client = self._client()
        kwargs = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format == "json":
            kwargs["response_format"] = {"type": "json_object"}
        response = await client.chat.completions.create(**kwargs)
        return response.choices[0].message.content.strip()

    @staticmethod
    def _extract_json(text: str) -> str:
        """兼容 DeepSeek 偶尔用 markdown 代码块包裹 JSON 的情况"""
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return text[start:end]
        return text
