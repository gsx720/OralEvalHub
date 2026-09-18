"""多智能体评分流水线编排

流程：Analyzer(证据提取) → 4 Grader(维度并行打分) → Critic(校验修正)
含降级机制：Analyzer 失败时 Grader 直接读文本；Critic 失败时透传初评。
"""

import asyncio
import os
import time
from typing import Dict
from models.base import BaseModelProvider
from services.agents.analyzer import AnalyzerAgent
from services.agents.grader import GraderAgent
from services.agents.critic import CriticAgent
from services.rubric_service import get_dimension_meta
from services.eval_logger import log, detail, EvalTimer, truncate

# 分阶段超时（秒），避免单阶段卡死拖垮整次评分
_ANALYZER_TIMEOUT = float(os.getenv("ANALYZER_TIMEOUT_SECONDS", "90"))
_GRADERS_TIMEOUT = float(os.getenv("GRADERS_TIMEOUT_SECONDS", "180"))
_CRITIC_TIMEOUT = float(os.getenv("CRITIC_TIMEOUT_SECONDS", "90"))


class EvaluationPipeline:
    """多智能体评分流水线"""

    def __init__(self):
        self.analyzer = AnalyzerAgent()
        self.grader = GraderAgent()
        self.critic = CriticAgent()

    async def run(self, model: BaseModelProvider,
                  transcript_parts: dict, image_desc: str = "", lang: str = "zh",
                  durations: dict = None, level: str = "") -> Dict:
        """执行完整三阶段评分

        返回结构（兼容现有聚合逻辑）：
        {"A":{score,comment,reasoning,...}, "B1":{...}, "B2":{...}, "C":{...},
         "overall_score", "overall_comment", "revision_notes", "pipeline_meta"}
        level: ab_initio / bsl / bhl，按课程级别校准评分尺度（空值保持原有行为）。
        """
        durations = durations or {}
        pipeline_start = time.perf_counter()
        meta = {"model": f"{model.model_name}", "level": level or "", "stages": {}}

        # 流水线启动日志
        p1_len = len(transcript_parts.get("part1", "") or "")
        p2_len = len(transcript_parts.get("part2", "") or "")
        p3_len = len(transcript_parts.get("part3", "") or "")
        img_len = len(image_desc or "")
        log("pipeline", f"评分流水线启动 | model={model.model_name} | "
            f"part1={p1_len}字 part2={p2_len}字 part3={p3_len}字 | image_desc={img_len}字")

        # ===== Stage 1: Analyzer 证据提取 =====
        evidence = {}
        with EvalTimer("pipeline", "Stage1 Analyzer 证据提取") as t1:
            try:
                evidence = await asyncio.wait_for(
                    self.analyzer.extract(model, transcript_parts, image_desc, lang=lang),
                    timeout=_ANALYZER_TIMEOUT,
                )
                meta["stages"]["analyzer"] = "ok"
                ev_counts = {k.replace("_evidence", ""): len(v) if isinstance(v, dict) else 0
                             for k, v in evidence.items() if k.endswith("_evidence")}
                log("pipeline", f"Analyzer 完成 | 证据维度={ev_counts}")
                detail("pipeline", f"Analyzer 证据内容 | {truncate(str(evidence), 600)}")
            except Exception as e:
                log("pipeline", f"Analyzer 失败，降级为 Grader 直读文本 | {type(e).__name__}: {e}", "WARN")
                evidence = {}
                meta["stages"]["analyzer"] = f"failed: {type(e).__name__}"
        meta["stages"]["analyzer_time"] = f"{t1.elapsed:.2f}s"

        # ===== Stage 2: 4 维度 Grader 并行打分 =====
        log("pipeline", "Stage2 4维度 Grader 并行打分开始")
        s2_start = time.perf_counter()
        dim_tasks = {
            dim: self.grader.grade(model, dim, evidence, transcript_parts, lang=lang,
                                   durations=durations, level=level)
            for dim in ("A", "B1", "B2", "C")
        }
        try:
            gathered = await asyncio.wait_for(
                asyncio.gather(*dim_tasks.values(), return_exceptions=True),
                timeout=_GRADERS_TIMEOUT,
            )
        except asyncio.TimeoutError:
            log("pipeline", "Stage2 Graders 整体超时，全部维度兜底", "WARN")
            gathered = [TimeoutError("graders_timeout")] * 4
            meta["stages"]["graders"] = "failed: TimeoutError"
        dim_results = {}
        for dim, res in zip(dim_tasks.keys(), gathered):
            if isinstance(res, Exception):
                log("pipeline", f"Grader {dim} 失败，使用中位兜底 | {type(res).__name__}: {res}", "WARN")
                dim_results[dim] = self._fallback_dim(dim)
                meta["stages"][f"grader_{dim}"] = f"failed: {type(res).__name__}"
            else:
                dim_results[dim] = res
                meta["stages"][f"grader_{dim}"] = "ok"
        s2_elapsed = time.perf_counter() - s2_start
        # 初评分数摘要
        init_scores = " ".join(f"{d}={dim_results[d].get('score', '?')}" for d in ("A", "B1", "B2", "C"))
        init_total = sum(dim_results[d].get("score", 0) for d in ("A", "B1", "B2", "C"))
        log("pipeline", f"Stage2 完成 | 耗时={s2_elapsed:.2f}s | 初评 {init_scores} | 初评总分={init_total}")
        for _dim, _r in dim_results.items():
            detail("grader", f"{_dim} 初评推理 | 分档={_r.get('band_match','?')} | "
                             f"证据={truncate(str(_r.get('evidence_cited','')), 150)} | "
                             f"推理={truncate(_r.get('reasoning',''), 300)}")
        meta["stages"]["graders_time"] = f"{s2_elapsed:.2f}s"

        # ===== Stage 3: Critic 终审校验 =====
        with EvalTimer("pipeline", "Stage3 Critic 终审校验") as t3:
            try:
                final = await asyncio.wait_for(
                    self.critic.review(model, dim_results, transcript_parts, image_desc,
                                       lang=lang, level=level),
                    timeout=_CRITIC_TIMEOUT,
                )
                meta["stages"]["critic"] = "ok"
                # 修正摘要
                revisions = final.get("revision_notes", [])
                rev_count = len(revisions) if revisions else 0
                final_total = final.get("overall_score", 0)
                if rev_count > 0:
                    rev_detail = "; ".join(
                        f"{r.get('dimension','?')}: {r.get('original','?')}→{r.get('revised','?')}"
                        for r in revisions if isinstance(r, dict)
                    )
                    log("critic", f"终审修正 {rev_count}处 | {rev_detail} | 最终总分={final_total}", "WARN")
                else:
                    log("critic", f"终审无修正 | 最终总分={final_total}")
            except Exception as e:
                log("pipeline", f"Critic 失败，透传初评 | {type(e).__name__}: {e}", "WARN")
                final = self._fallback_critic(dim_results)
                meta["stages"]["critic"] = f"failed: {type(e).__name__}"
        meta["stages"]["critic_time"] = f"{t3.elapsed:.2f}s"

        # 流水线完成日志
        total_elapsed = time.perf_counter() - pipeline_start
        final_scores = " ".join(f"{d}={final.get(d, {}).get('score', '?')}" for d in ("A", "B1", "B2", "C"))
        log("pipeline", f"评分完成 | 总耗时={total_elapsed:.2f}s | 最终 {final_scores} | "
            f"总分={final.get('overall_score', '?')}/{30}")
        meta["total_time"] = f"{total_elapsed:.2f}s"

        final["pipeline_meta"] = meta
        from services.agents.score_normalize import normalize_report
        return normalize_report(final)

    @staticmethod
    def _fallback_dim(dim: str) -> dict:
        """某维度 Grader 失败时的兜底（取中位档）"""
        meta = get_dimension_meta(dim)
        bands = meta.get("bands", [])
        # 取中间档的中间分作为兜底
        if len(bands) >= 2:
            mid_band = bands[len(bands) // 2]
            score = (mid_band["min"] + mid_band["max"]) // 2
        else:
            score = 0
        return {
            "dimension": dim,
            "score": score,
            "comment": "（该维度评分异常，已使用兜底分数，请人工复核）",
            "reasoning": "Grader 调用失败",
            "evidence_cited": [],
            "band_match": "",
        }

    @staticmethod
    def _fallback_critic(dim_results: dict) -> dict:
        """Critic 失败时透传初评，overall 取四维度之和"""
        output = {}
        total = 0
        comments = []
        for dim in ("A", "B1", "B2", "C"):
            r = dim_results.get(dim, {})
            score = r.get("score", 0)
            total += score
            comments.append(f"{dim}：{r.get('comment', '')}")
            output[dim] = {
                "score": score,
                "comment": r.get("comment", ""),
                "reasoning": r.get("reasoning", ""),
                "evidence_cited": r.get("evidence_cited", []),
                "band_match": r.get("band_match", ""),
            }
        output["overall_score"] = total
        output["overall_comment"] = "\n".join(comments)
        output["revision_notes"] = []
        output["consistency_check"] = "Critic 不可用，未做跨维度校验"
        return output


# 模块级单例（避免每次评分重建 Agent）
_pipeline_instance = None


def get_pipeline() -> EvaluationPipeline:
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = EvaluationPipeline()
    return _pipeline_instance
