from abc import ABC, abstractmethod
from pydantic import BaseModel
from typing import Optional

class ScoreResult(BaseModel):
    A: dict
    B1: dict
    B2: dict
    C: dict
    overall_score: int
    overall_comment: str

class BaseModelProvider(ABC):
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self.api_key = api_key

    @abstractmethod
    async def evaluate(self, system_prompt: str, user_prompt: str) -> ScoreResult:
        pass

    @abstractmethod
    async def chat(self, system: str, user: str,
                   temperature: float = 0.2, response_format: str = "json",
                   max_tokens: int = 1500) -> str:
        """通用对话接口，返回模型原始文本输出。

        多智能体流水线通过此方法调用各 Agent，不经过 evaluate 的固定 ScoreResult 约束。
        - response_format="json" 时尽量要求模型返回 JSON（取决于 provider 能力）
        - 返回原始字符串，由调用方自行解析
        """
        pass