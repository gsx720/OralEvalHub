"""评分标准（Rubric）加载服务

从 rubric/standards.json 读取结构化的 BSL 评分标准，
按维度返回可拼入 Prompt 的文本块，支持版本化与动态读取。

代码保护打包后，rubric/*.json 会被删除，此时优先从内联模块
rubric._embedded 读取（编译进 .so 的常量）；本地开发时回退到读 JSON 文件。
"""

import os
import json
from functools import lru_cache
from services.eval_logger import log

STANDARDS_FILE = os.path.join(os.path.dirname(__file__), "..", "rubric", "standards.json")
SCORING_GUIDE_FILE = os.path.join(os.path.dirname(__file__), "..", "rubric", "scoring_guide.json")
COURSE_THEMES_FILE = os.path.join(os.path.dirname(__file__), "..", "rubric", "course_themes.json")

# 四个评分维度的标识
DIMENSIONS = ["A", "B1", "B2", "C"]


# ===== 课程级别（Ab initio / B SL / B HL）对应的评分尺度与出题难度 =====
# 说明：官方四条准则的分档描述对三个级别一致（同一套 BSL 评估标准），
# 但同一份表现在不同级别中的定位不同。这里给出「按级别校准」的明确指令，
# 让 Grader / AI 考官知道当前考生属于哪个级别，从而调整评分与出题难度。
LEVEL_PROFILES = {
    "ab_initio": {
        "name": "Ab initio（初级语言课程 / 零起点）",
        "expectation": (
            "考生为初学者，语言积累有限。评分以「是否敢于表达、能否用简单语言传达基本信息」为主，"
            "词汇与句型简单、语法错误较多、停顿较多都属于该级别的正常表现，不应据此压低分数。"
            "介于两档之间时应优先给较高分档。"
        ),
        "question": (
            "考生处于 Ab initio 初级水平，中文词汇量有限。问题必须用最基础的词汇与短句（15-30 字），"
            "聚焦具体、可感知的事物（图片里有什么、你平时怎么做），避免抽象概念、假设推演与价值判断类大题。"
        ),
    },
    "bsl": {
        "name": "B SL（Language B 标准级）",
        "expectation": (
            "考生为语言 B 标准级。评分按官方四条准则的分档描述执行，"
            "兼顾语言准确性与内容深度，不额外提高标准，也不因留学生身份而系统性地压低分数。"
        ),
        "question": (
            "考生处于 B SL 标准级。问题应具体、有明确指向（15-50 字），"
            "既要引导考生描述细节，也要引导其表达个人观点与文化比较，难度保持在标准级范围。"
        ),
    },
    "bhl": {
        "name": "B HL（Language B 高级）",
        "expectation": (
            "考生为语言 B 高级别，要求更高的语言复杂度与思想深度。"
            "评分时在相同分档描述下，更看重词汇多样性、复杂句式的运用、观点展开的层次与逻辑，"
            "以及能否主动延伸到更广的文化/社会层面。"
        ),
        "question": (
            "考生处于 B HL 高级别。问题可以更具思辨性与抽象度（20-60 字），"
            "鼓励考生进行比较、评价、假设推演与批判性思考，例如「有人认为……，你怎么看？为什么？」。"
        ),
    },
}


def get_level_directive(level: str, for_question: bool = False) -> str:
    """返回按课程级别校准的指令文本（拼接进 Grader / AI 考官 Prompt）

    level: ab_initio / bsl / bhl（空值表示未指定，返回空字符串，保持原有行为）
    for_question=True 时返回「出题难度适配」指令，否则返回「评分尺度校准」指令。
    """
    profile = LEVEL_PROFILES.get((level or "").strip().lower())
    if not profile:
        return ""
    if for_question:
        return f"\n\n【考生水平适配（必须遵守）】{profile['question']}"
    return (
        f"\n\n【本次评估的课程级别】{profile['name']}"
        f"\n【评分尺度校准（必须遵守）】{profile['expectation']}"
        "注意：分档区间与维度满分不变，只调整对该级别考生的合理预期。"
    )


def get_level_name(level: str) -> str:
    """返回课程级别的展示名称（未配置时原样返回）"""
    profile = LEVEL_PROFILES.get((level or "").strip().lower())
    return profile["name"] if profile else (level or "")


def _try_load_embedded(name: str):
    """尝试从内联模块读取（打包后优先路径）。
    返回 None 表示未内联，需要回退到文件读取。
    """
    try:
        from rubric import _embedded
        if name == "standards":
            return _embedded.get_standards()
        if name == "scoring_guide":
            return _embedded.get_scoring_guide()
        if name == "course_themes":
            return _embedded.get_course_themes()
    except Exception:
        pass
    return None


@lru_cache(maxsize=1)
def load_standards() -> dict:
    """加载评分标准（带缓存）。优先内联模块，回退到 JSON 文件。"""
    data = _try_load_embedded("standards")
    if data is None:
        with open(STANDARDS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    log("rubric", f"评分标准已加载 | version={data.get('version')} | 维度={list(data.get('dimensions', {}).keys())}")
    return data


@lru_cache(maxsize=1)
def load_scoring_guide() -> dict:
    """加载官方评分方法论（带缓存）。优先内联模块，回退到 JSON 文件。"""
    data = _try_load_embedded("scoring_guide")
    if data is None:
        with open(SCORING_GUIDE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    log("rubric", f"评分方法论已加载 | version={data.get('version')} | 含最符合法/介于两档策略/各维度独立等")
    return data


@lru_cache(maxsize=1)
def load_course_themes() -> dict:
    """加载课程规定性主题（带缓存）。优先内联模块，回退到 JSON 文件。"""
    data = _try_load_embedded("course_themes")
    if data is None:
        with open(COURSE_THEMES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    themes = [t.get("name", "") for t in data.get("themes", [])]
    log("rubric", f"课程主题已加载 | version={data.get('version')} | {len(themes)}个主题={themes}")
    return data


def get_dimension_meta(dim: str) -> dict:
    """获取某维度的元信息（名称、分值范围、适用部分、关注点）"""
    standards = load_standards()
    return standards["dimensions"][dim]


def get_rubric_block(dim: str) -> str:
    """返回某维度可直接拼入 Prompt 的 Rubric 文本块"""
    meta = get_dimension_meta(dim)
    lines = [
        f"【维度 {dim}：{meta['name']}】（分值范围 {meta['range']}）",
        f"适用范围：{meta['applies_to_desc']}",
        f"评分关注：{meta['focus']}",
        "各分档描述：",
    ]
    for band in meta["bands"]:
        lines.append(f"- {band['range']} 分：{band['desc']}")
    return "\n".join(lines)


def get_scoring_philosophy() -> str:
    """返回评分理念文本（注入各 Grader/Critic Prompt）"""
    return load_standards().get("scoring_philosophy", "")


def get_key_rules() -> str:
    """返回关键规则文本"""
    rules = load_standards().get("key_rules", [])
    if not rules:
        return ""
    return "关键规则：\n" + "\n".join(f"{i}. {r}" for i, r in enumerate(rules, 1))


def get_scoring_guide_text() -> str:
    """返回官方评分方法论文本块（注入 Grader/Critic Prompt）

    包含最符合法、介于两档给分策略、整数评分、各维度独立、最高分不代表完美等。
    """
    guide = load_scoring_guide()
    lines = ["【官方评分方法论（必须严格遵循）】"]

    bfm = guide.get("best_fit_method", {})
    lines.append(f"■ {bfm.get('title', '')}")
    lines.append(f"  原则：{bfm.get('principle', '')}")
    if bfm.get("note"):
        lines.append(f"  注意：{bfm['note']}")

    btw = guide.get("between_bands_rule", {})
    lines.append(f"\n■ {btw.get('title', '')}")
    lines.append(f"  原则：{btw.get('principle', '')}")

    lines.append(f"\n■ 整数评分：{guide.get('integer_scoring', '')}")

    ind = guide.get("independence_of_criteria", {})
    lines.append(f"\n■ {ind.get('title', '')}")
    lines.append(f"  原则：{ind.get('principle', '')}")

    maxp = guide.get("maximum_score_principle", {})
    lines.append(f"\n■ {maxp.get('title', '')}")
    lines.append(f"  原则：{maxp.get('principle', '')}")

    bal = guide.get("comprehensive_balance", {})
    lines.append(f"\n■ {bal.get('title', '')}")
    lines.append(f"  原则：{bal.get('principle', '')}")

    lines.append(f"\n■ 不设及格/不及格界线：{guide.get('no_pass_fail_boundary', '')}")

    return "\n".join(lines)


def get_course_themes_text() -> str:
    """返回课程规定性主题文本块（注入 B1/B2 维度 Grader Prompt）

    帮助模型判断考生表达是否与课程主题/文化相关。
    """
    data = load_course_themes()
    lines = [
        "【课程规定性主题（判断主题相关性参考）】",
        data.get("guiding_principle", ""),
        "",
    ]
    for i, theme in enumerate(data.get("themes", []), 1):
        topics = "、".join(theme.get("topics", []))
        lines.append(f"{i}. {theme.get('name', '')}：{topics}")
    return "\n".join(lines)


def get_band_for_score(dim: str, score: int) -> dict | None:
    """根据分数返回所属分档（用于校验 score 是否落在 band 区间）"""
    meta = get_dimension_meta(dim)
    for band in meta["bands"]:
        if band["min"] <= score <= band["max"]:
            return band
    return None


def get_applicable_text(dim: str, transcript_parts: dict) -> str:
    """根据维度的 applies_to，返回该维度应当参考的转写文本片段"""
    meta = get_dimension_meta(dim)
    applies_to = meta.get("applies_to", [])
    parts = []
    label_map = {"part1": "第1部分（个人陈述）", "part2": "第2部分（后续讨论）", "part3": "第3部分（综合讨论）"}
    for p in applies_to:
        text = transcript_parts.get(p, "").strip()
        if text:
            parts.append(f"【{label_map.get(p, p)}】\n{text}")
    return "\n\n".join(parts) if parts else "（本维度适用的文本部分为空）"


def reload_standards():
    """清空缓存，强制重新读取（修改 rubric/ 下任意 JSON 后调用）"""
    load_standards.cache_clear()
    load_scoring_guide.cache_clear()
    load_course_themes.cache_clear()
