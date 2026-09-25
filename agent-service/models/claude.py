import json
from anthropic import AsyncAnthropic
from .base import BaseModelProvider, ScoreResult


class ClaudeModel(BaseModelProvider):
    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        client = AsyncAnthropic(api_key=self.api_key)
        response = await client.messages.create(
            model=self.model_name,
            max_tokens=2048,
            system=system_prompt,
            messages=[
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
        )
        content = response.content[0].text
        json_str = self._extract_json(content)
        data = json.loads(json_str)
        return ScoreResult(**data)

    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        """通用对话接口（多智能体流水线使用）"""
        client = AsyncAnthropic(api_key=self.api_key)
        response = await client.messages.create(
            model=self.model_name,
            max_tokens=max_tokens,
            system=system,
            messages=[
                {"role": "user", "content": user}
            ],
            temperature=temperature,
        )
        return response.content[0].text.strip()

    @staticmethod
    def _extract_json(text: str) -> str:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return text[start:end]
        return text
