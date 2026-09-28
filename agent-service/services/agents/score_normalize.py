"""评分结果规范化：分档 clamp、总分与分维一致性。"""

from __future__ import annotations

from typing import Any

from services.rubric_service import get_dimension_meta

_DIM_MAX = {"A": 12, "B1": 6, "B2": 6, "C": 6}


def clamp_dim_score(dim: str, score: Any) -> int:
    try:
        s = int(score)
    except Exception:
        s = 0
    meta = get_dimension_meta(dim) or {}
    bands = meta.get("bands") or []
    lo, hi = 0, _DIM_MAX.get(dim, 6)
    if bands:
        lo = min(b.get("min", lo) for b in bands)
        hi = max(b.get("max", hi) for b in bands)
    return max(lo, min(hi, s))


def normalize_report(report: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    total = 0
    for dim in ("A", "B1", "B2", "C"):
        block = report.get(dim) or {}
        if not isinstance(block, dict):
            block = {}
        raw = block.get("score", 0)
        clamped = clamp_dim_score(dim, raw)
        if clamped != raw:
            warnings.append(f"{dim} score clamped {raw}->{clamped}")
        block["score"] = clamped
        block.setdefault("comment", "")
        report[dim] = block
        total += clamped

    reported = report.get("overall_score")
    try:
        reported_i = int(reported) if reported is not None else total
    except Exception:
        reported_i = total
    if reported_i != total:
        warnings.append(f"overall_score {reported_i} != sum {total}, use sum")
        report["overall_score"] = total
    else:
        report["overall_score"] = reported_i

    report.setdefault("overall_comment", "")
    report.setdefault("revision_notes", [])
    meta = report.get("pipeline_meta") or {}
    if warnings:
        meta["warnings"] = warnings
    report["pipeline_meta"] = meta
    return report
