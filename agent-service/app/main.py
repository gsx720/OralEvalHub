"""Agent HTTP 入口：供 Java 业务中台调用。

对齐桌面项目能力：request_id 贯穿日志、阶段超时、信号量背压、retriable 错误约定。
评分核心：models + services.agents + evaluation_pipeline
"""

from __future__ import annotations

import asyncio
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from services.evaluation_pipeline import get_pipeline
from services.eval_logger import get_logger, set_request_id, reset_request_id
from services.model_registry import get_model_instance
from models.mock import MockModel

app = FastAPI(title="OralEval Hub Agent Service", version="1.0.0")
_log = get_logger("agent.api")

SCORE_SEMAPHORE = asyncio.Semaphore(int(os.getenv("MAX_CONCURRENT_SCORING", "10")))
SCORE_TIMEOUT = float(os.getenv("SCORE_TIMEOUT_SECONDS", "600"))
MAX_PART_CHARS = int(os.getenv("MAX_PART_CHARS", "20000"))


class EvaluateReq(BaseModel):
    topic_title: str = ""
    part1: str = Field(default="")
    part2: str = Field(default="")
    part3: str = Field(default="")
    image_desc: str = ""
    level: str = "bsl"
    lang: str = "zh"
    provider: str = ""
    model_name: str = ""
    # 对齐桌面：各 part 录音时长（秒），供 B1 等维度参考
    durations: dict[str, float] | None = None

    @model_validator(mode="after")
    def _validate_parts(self):
        parts = [self.part1 or "", self.part2 or "", self.part3 or ""]
        if not any(p.strip() for p in parts):
            raise ValueError("part1/part2/part3 不能全部为空")
        for i, p in enumerate(parts, start=1):
            if len(p) > MAX_PART_CHARS:
                raise ValueError(f"part{i} 超过长度上限 {MAX_PART_CHARS}")
        return self


def _build_model(req: EvaluateReq):
    mock = os.getenv("AGENT_MOCK", "1") == "1"
    api_key = os.getenv("LLM_API_KEY", "")
    if mock or not api_key:
        return MockModel(model_name="mock-local", api_key="mock"), True

    provider = req.provider or os.getenv("LLM_PROVIDER", "openai")
    model_name = req.model_name or os.getenv("LLM_MODEL", "gpt-4o-mini")
    return get_model_instance(provider, model_name, api_key), False


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    token = set_request_id(rid)
    request.state.request_id = rid
    try:
        response = await call_next(request)
        response.headers["X-Request-Id"] = rid
        return response
    finally:
        reset_request_id(token)


@app.get("/health")
async def health():
    return {
        "status": "UP",
        "mock": os.getenv("AGENT_MOCK", "1") == "1",
        "pipeline": "Analyzer -> Grader(A/B1/B2/C) -> Critic",
        "score_timeout_seconds": SCORE_TIMEOUT,
        "max_concurrent_scoring": int(os.getenv("MAX_CONCURRENT_SCORING", "10")),
    }


@app.post("/api/v1/evaluate")
async def evaluate(req: EvaluateReq, request: Request):
    rid = getattr(request.state, "request_id", "-")
    model, is_mock = _build_model(req)
    pipeline = get_pipeline()
    _log.info(
        "evaluate start | mock=%s level=%s p1=%s p2=%s p3=%s",
        is_mock,
        req.level,
        len(req.part1 or ""),
        len(req.part2 or ""),
        len(req.part3 or ""),
    )

    async def _run():
        async with SCORE_SEMAPHORE:
            report = await pipeline.run(
                model,
                {
                    "part1": req.part1 or "",
                    "part2": req.part2 or "",
                    "part3": req.part3 or "",
                },
                image_desc=req.image_desc or req.topic_title or "",
                lang=req.lang or "zh",
                durations=req.durations or {},
                level=req.level or "bsl",
            )
            meta = report.get("pipeline_meta") or {}
            meta["mode"] = "mock" if is_mock else "llm"
            meta["request_id"] = rid
            report["pipeline_meta"] = meta
            return report

    try:
        report = await asyncio.wait_for(_run(), timeout=SCORE_TIMEOUT)
        _log.info(
            "evaluate done | score=%s stages=%s",
            report.get("overall_score"),
            (report.get("pipeline_meta") or {}).get("stages"),
        )
        return report
    except asyncio.TimeoutError:
        _log.warning("evaluate timeout")
        return JSONResponse(
            status_code=504,
            content={
                "error": "evaluation_timeout",
                "retriable": True,
                "detail": f"评分超过 {SCORE_TIMEOUT}s",
                "request_id": rid,
            },
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content={
                "error": "bad_request",
                "retriable": False,
                "detail": str(e),
                "request_id": rid,
            },
        )
    except Exception as e:
        overloaded = "Semaphore" in type(e).__name__
        _log.error("evaluate failed | %s", e, exc_info=True)
        return JSONResponse(
            status_code=503 if overloaded else 500,
            content={
                "error": "evaluation_failed",
                "retriable": True,
                "detail": str(e),
                "request_id": rid,
            },
        )


@app.exception_handler(Exception)
async def unhandled(request, exc):
    if isinstance(exc, HTTPException):
        raise exc
    return JSONResponse(
        status_code=500,
        content={"error": "internal", "retriable": True, "detail": str(exc)},
    )
