import os
import json
from dotenv import load_dotenv

load_dotenv()

# 持久化文件路径（独立于 .env，避免触发 uvicorn reload）
KEYS_FILE = os.path.join(os.path.dirname(__file__), ".api_keys.json")

# 评分模式开关：
# - "pipeline"（默认）：多智能体三阶段（Analyzer → 4 Grader → Critic）
# - "legacy"：原始单次 Prompt 调用（向后兼容）
# 通过环境变量 EVALUATION_MODE 覆盖，便于灰度切换
EVALUATION_MODE = os.getenv("EVALUATION_MODE", "pipeline").lower()

# 支持的模型提供商及其默认模型名
# scoring=True 表示该 provider 参与评分；scoring=False 表示仅用于音频（ASR/TTS）等
MODEL_REGISTRY = {
    "openai": {"env_key": "OPENAI_API_KEY", "model_name": "gpt-4o", "display_name": "OpenAI GPT-4o", "scoring": True},
    "anthropic": {"env_key": "ANTHROPIC_API_KEY", "model_name": "claude-3-5-sonnet-20240620", "display_name": "Anthropic Claude", "scoring": True},
    "google": {"env_key": "GEMINI_API_KEY", "model_name": "gemini-1.5-pro", "display_name": "Google Gemini", "scoring": True},
    "qwen": {"env_key": "QWEN_API_KEY", "model_name": "qwen-max", "display_name": "通义千问", "scoring": False},
    "deepseek": {"env_key": "DEEPSEEK_API_KEY", "model_name": "deepseek-chat", "display_name": "DeepSeek", "scoring": True},
}

# 运行时 API Key 存储（每个 provider 支持多个 key 轮询）
_runtime_keys: dict[str, list[str]] = {}
_key_index: dict[str, int] = {}

# 模型分级：类型1/2 用快模型（低延迟、低成本），类型3 用强模型
FAST_MODEL_PROVIDER = os.getenv("FAST_MODEL_PROVIDER", "deepseek")
FAST_MODEL_NAME = os.getenv("FAST_MODEL_NAME", "deepseek-chat")

# 从持久化文件加载（兼容旧版单 key 格式 {"provider": "key"}）
#
# 热加载说明：原先只在进程启动时读一次，导致「在管理端新配的密钥，正在运行的
# worker 进程读不到，必须重启容器」才生效。现在按文件修改时间做增量重载——
# get_api_keys() 每次调用都会带一次 getmtime 判断（开销可忽略），文件一变即生效。
_keys_mtime: float = 0.0
_keys_loaded: bool = False


def _load_persisted_keys(force: bool = False):
    global _keys_mtime, _keys_loaded
    if not os.path.exists(KEYS_FILE):
        _keys_loaded = True
        return
    try:
        mtime = os.path.getmtime(KEYS_FILE)
    except OSError:
        mtime = 0.0
    # 文件没变就不重复解析
    if not force and _keys_loaded and mtime <= _keys_mtime:
        return
    try:
        with open(KEYS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for provider, val in data.items():
            if provider not in MODEL_REGISTRY:
                continue
            if isinstance(val, str):
                keys = [val] if val else []
            elif isinstance(val, list):
                keys = [k for k in val if k]
            else:
                keys = []
            if keys:
                _runtime_keys[provider] = keys
                os.environ[MODEL_REGISTRY[provider]["env_key"]] = keys[0]
        _keys_mtime = mtime
        _keys_loaded = True
    except Exception:
        pass


_load_persisted_keys(force=True)


def get_api_keys(provider: str) -> list[str]:
    """返回某提供商的全部 API Key（可为空）；环境变量也支持逗号分隔多 key"""
    _load_persisted_keys()   # 文件被管理端改动后立即生效（含 worker 进程）
    if provider in _runtime_keys:
        return [k for k in _runtime_keys[provider] if k]
    env_key = MODEL_REGISTRY.get(provider, {}).get("env_key", "")
    val = os.getenv(env_key, "")
    return [k.strip() for k in val.split(",") if k.strip()] if val else []


def get_api_key(provider: str) -> str | None:
    """返回某提供商的第一个 API Key（兼容旧调用）"""
    keys = get_api_keys(provider)
    return keys[0] if keys else None


def next_api_key(provider: str) -> str | None:
    """轮询获取某提供商的下一个 API Key（多 key 负载均衡）"""
    keys = get_api_keys(provider)
    if not keys:
        return None
    idx = _key_index.get(provider, 0) % len(keys)
    _key_index[provider] = idx + 1
    return keys[idx]


def set_api_key(provider: str, api_key: str):
    """设置 API Key（支持逗号分隔多 key；内存 + 持久化到 JSON 文件）"""
    keys = [k.strip() for k in (api_key or "").split(",") if k.strip()]
    _runtime_keys[provider] = keys
    env_key = MODEL_REGISTRY.get(provider, {}).get("env_key", "")
    if env_key and keys:
        os.environ[env_key] = keys[0]
    # 持久化到独立文件，不触发 uvicorn reload
    _persist_keys()


def _persist_keys():
    """将运行时 keys 持久化到 JSON 文件"""
    data = {}
    for provider, keys in _runtime_keys.items():
        if keys:
            data[provider] = keys
    with open(KEYS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_active_models() -> list[dict]:
    """返回所有有 API Key 的模型配置"""
    result = []
    for provider, info in MODEL_REGISTRY.items():
        keys = get_api_keys(provider)
        result.append({
            "provider": provider,
            "model_name": info["model_name"],
            "display_name": info["display_name"],
            "api_key": keys[0] if keys else "",
            "key_count": len(keys),
            "is_active": bool(keys),
        })
    return result


def get_active_model_configs() -> list[dict]:
    """返回激活的「评分」模型调用配置（每个 scoring provider 一条，key 轮询）"""
    configs = []
    for m in get_active_models():
        if m["is_active"] and MODEL_REGISTRY.get(m["provider"], {}).get("scoring", True):
            key = next_api_key(m["provider"])
            configs.append({"provider": m["provider"], "model_name": m["model_name"], "api_key": key})
    return configs


def get_fast_model_config() -> dict | None:
    """返回类型1/2 用的快模型配置（含轮询 key）"""
    key = next_api_key(FAST_MODEL_PROVIDER) or get_api_key(FAST_MODEL_PROVIDER)
    if not key:
        return None
    return {"provider": FAST_MODEL_PROVIDER, "model_name": FAST_MODEL_NAME, "api_key": key}
