from models.base import BaseModelProvider
from models.openai import OpenAIModel
from models.qwen import QwenModel
from models.deepseek import DeepSeekModel


_REGISTRY: dict[str, type[BaseModelProvider]] = {
    "openai": OpenAIModel,
    "qwen": QwenModel,
    "deepseek": DeepSeekModel,
}

# 延迟导入（可能未安装对应 SDK）
_OPTIONAL_REGISTRY = {}


def _try_register_optional():
    try:
        from models.claude import ClaudeModel
        _OPTIONAL_REGISTRY["anthropic"] = ClaudeModel
    except ImportError:
        pass
    try:
        from models.gemini import GeminiModel
        _OPTIONAL_REGISTRY["google"] = GeminiModel
    except ImportError:
        pass


def get_model_instance(provider: str, model_name: str, api_key: str) -> BaseModelProvider:
    """根据 provider 名称返回对应的模型实例"""
    _try_register_optional()
    _REGISTRY.update(_OPTIONAL_REGISTRY)
    cls = _REGISTRY.get(provider)
    if cls is None:
        raise ValueError(f"未知的模型提供商: {provider}，可选: {list(_REGISTRY.keys())}")
    return cls(model_name=model_name, api_key=api_key)
