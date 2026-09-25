import json
import google.generativeai as genai
from .base import BaseModelProvider, ScoreResult


class GeminiModel(BaseModelProvider):
    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        genai.configure(api_key=self.api_key)
        model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=system_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )
        response = await model.generate_content_async(user_prompt)
        content = response.text
        json_str = self._extract_json(content)
        data = json.loads(json_str)
        return ScoreResult(**data)

    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        """通用对话接口（多智能体流水线使用）"""
        genai.configure(api_key=self.api_key)
        gen_config_kwargs = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if response_format == "json":
            gen_config_kwargs["response_mime_type"] = "application/json"
        model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=system,
            generation_config=genai.types.GenerationConfig(**gen_config_kwargs),
        )
        response = await model.generate_content_async(user)
        return response.text.strip()

    @staticmethod
    def _extract_json(text: str) -> str:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return text[start:end]
        return text
