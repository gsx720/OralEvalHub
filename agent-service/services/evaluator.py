import os
import statistics
import asyncio
from typing import List, Dict
from models.base import ScoreResult, BaseModelProvider
from config import get_active_model_configs, EVALUATION_MODE
from services.model_registry import get_model_instance

# ===== 高并发保护 =====
# 同时进行的评分任务数上限（每个任务内部还会并发调用多个模型）
# 用于在多人同时考试时对 LLM 上游做背压，避免瞬时并发打爆 API 触发限流
SCORE_SEMAPHORE = asyncio.Semaphore(int(os.getenv("MAX_CONCURRENT_SCORING", "10")))
# 单次评分整体超时（秒）
_SCORE_TIMEOUT = float(os.getenv("SCORE_TIMEOUT_SECONDS", "600"))


async def multi_model_evaluate(transcript_parts: dict, image_desc: str = None, lang: str = "zh",
                               durations: dict = None, level: str = "") -> Dict:
    """多模型评分入口

    根据 EVALUATION_MODE 环境变量选择评分策略：
    - pipeline（默认）：多智能体三阶段（Analyzer → 4 Grader → Critic）
    - legacy：原始单次 Prompt 调用

    lang: zh / en。决定各 Agent 评语 / 推理 / overall_comment 的输出语言。
    durations: {part1, part2, part3} 各阶段录音时长（秒），用于 B1 时长评估。
    level: ab_initio / bsl / bhl。按课程级别校准评分尺度（空值保持原有行为）。
    """
    async with SCORE_SEMAPHORE:
        if EVALUATION_MODE == "legacy":
            return await _legacy_evaluate(transcript_parts, image_desc, lang)
        return await _pipeline_evaluate(transcript_parts, image_desc, lang,
                                        durations=durations, level=level)


# ===================== Pipeline 模式（多智能体） =====================

async def _pipeline_evaluate(transcript_parts: dict, image_desc: str = None, lang: str = "zh",
                             durations: dict = None, level: str = "") -> Dict:
    from services.evaluation_pipeline import get_pipeline
    pipeline = get_pipeline()

    tasks = []
    model_infos = []
    for cfg in get_active_model_configs():
        try:
            model: BaseModelProvider = get_model_instance(cfg["provider"], cfg["model_name"], cfg["api_key"])
            tasks.append(pipeline.run(model, transcript_parts, image_desc or "", lang=lang,
                                      durations=durations or {}, level=level))
            model_infos.append({"provider": cfg["provider"], "model_name": cfg["model_name"]})
        except Exception:
            continue

    results = await asyncio.wait_for(
        asyncio.gather(*tasks, return_exceptions=True), timeout=_SCORE_TIMEOUT
    )

    valid_results = []
    used_models = []
    for res, info in zip(results, model_infos):
        if isinstance(res, dict):
            valid_results.append(res)
            used_models.append(info)

    if not valid_results:
        raise ValueError("没有有效的评判模型，请检查API密钥配置")

    final_scores = {
        "A": _aggregate_dim(valid_results, "A"),
        "B1": _aggregate_dim(valid_results, "B1"),
        "B2": _aggregate_dim(valid_results, "B2"),
        "C": _aggregate_dim(valid_results, "C"),
        "overall_score": _median_int([r.get("overall_score", 0) for r in valid_results]),
        "overall_comment": "\n---\n".join([r.get("overall_comment", "") for r in valid_results if r.get("overall_comment")]),
    }

    # 汇总各模型的修正说明（供评委查看）
    revision_notes_all = []
    consistency_all = []
    for r in valid_results:
        if r.get("revision_notes"):
            revision_notes_all.extend(r["revision_notes"])
        if r.get("consistency_check"):
            consistency_all.append(r["consistency_check"])

    return {
        "final_evaluation": final_scores,
        "individual_results": valid_results,
        "models_used": used_models,
        "level": level or "",
        "revision_notes": revision_notes_all,
        "consistency_check": "\n---\n".join(consistency_all) if consistency_all else "",
        "evaluation_mode": "pipeline",
    }


def _aggregate_dim(results: list, dim: str) -> dict:
    """聚合某维度：分数取中位数，评语/推理拼接保留溯源"""
    scores = [r.get(dim, {}).get("score", 0) for r in results]
    comments = [r.get(dim, {}).get("comment", "") for r in results]
    reasonings = [r.get(dim, {}).get("reasoning", "") for r in results]
    evidence = []
    bands = []
    for r in results:
        ev = r.get(dim, {}).get("evidence_cited", [])
        if ev:
            evidence.extend(ev if isinstance(ev, list) else [ev])
        band = r.get(dim, {}).get("band_match", "")
        if band:
            bands.append(band)

    return {
        "score": _median_int(scores),
        "comment": "\n".join(c for c in comments if c),
        "reasoning": "\n---\n".join(r for r in reasonings if r),
        "evidence_cited": evidence,
        "band_match": bands[0] if bands else "",
    }


def _median_int(lst):
    return int(statistics.median(lst))


# ===================== Legacy 模式（原单次 Prompt） =====================

async def _legacy_evaluate(transcript_parts: dict, image_desc: str = None, lang: str = "zh") -> Dict:
    """原始单次 Prompt 调用 + 中位数聚合（向后兼容）"""
    from prompts.system_prompt import SYSTEM_PROMPT
    from prompts.templates import build_user_prompt
    user_prompt = build_user_prompt(
        transcript_parts.get("part1", ""),
        transcript_parts.get("part2", ""),
        transcript_parts.get("part3", ""),
        image_desc
    )
    # 评语语言指令注入（英文模式下要求模型用英文撰写评语）
    is_en = (lang or "zh").lower().startswith("en")
    lang_directive = (
        "\n\n[Language Requirement] Please write ALL comments and overall evaluations in English."
        if is_en else
        "\n\n【语言要求】请用中文撰写所有评语与总体评价。"
    )
    user_prompt = user_prompt + lang_directive

    tasks = []
    model_infos = []
    for cfg in get_active_model_configs():
        try:
            model: BaseModelProvider = get_model_instance(cfg["provider"], cfg["model_name"], cfg["api_key"])
            tasks.append(model.evaluate(SYSTEM_PROMPT, user_prompt))
            model_infos.append({"provider": cfg["provider"], "model_name": cfg["model_name"]})
        except Exception:
            continue

    results: List[ScoreResult] = await asyncio.wait_for(
        asyncio.gather(*tasks, return_exceptions=True), timeout=_SCORE_TIMEOUT
    )

    valid_results = []
    used_models = []
    for res, info in zip(results, model_infos):
        if isinstance(res, ScoreResult):
            valid_results.append(res)
            used_models.append(info)

    if len(valid_results) < 1:
        raise ValueError("没有有效的评判模型，请检查API密钥配置")

    final_scores = {
        "A": {"score": _median_int([r.A["score"] for r in valid_results]),
              "comment": "\n".join([r.A["comment"] for r in valid_results])},
        "B1": {"score": _median_int([r.B1["score"] for r in valid_results]),
               "comment": "\n".join([r.B1["comment"] for r in valid_results])},
        "B2": {"score": _median_int([r.B2["score"] for r in valid_results]),
               "comment": "\n".join([r.B2["comment"] for r in valid_results])},
        "C": {"score": _median_int([r.C["score"] for r in valid_results]),
              "comment": "\n".join([r.C["comment"] for r in valid_results])},
        "overall_score": _median_int([r.overall_score for r in valid_results]),
        "overall_comment": "\n---\n".join([r.overall_comment for r in valid_results])
    }

    return {
        "final_evaluation": final_scores,
        "individual_results": [r.model_dump() for r in valid_results],
        "models_used": used_models,
        "evaluation_mode": "legacy",
    }
