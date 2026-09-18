"""统一日志工具（应用日志 + 评分流水线日志 + 操作审计日志）

能力：
1. 应用级日志：get_logger(name) —— 控制台 + 滚动文件，自动带 request_id。
2. 评分流水线日志：log() / detail() / EvalTimer / truncate()（EVAL_LOG_VERBOSE 控制详细日志）。
3. 操作审计日志：audit_event(...) —— 独立 audit.log，每行一条 JSON，便于事后追责与排障。

应用日志格式：
  2026-09-03 12:00:00 [INFO ] [rid=3f9a…] [app] GET /api/meta -> 200 | 12ms | ip=1.2.3.4

审计日志格式（audit.log，每行一条 JSON）：
  {"ts":"2026-09-03 12:00:00","rid":"3f9a…","action":"auth.login","result":"ok",
   "uid":"u-1","username":"student","role":"student","ip":"1.2.3.4","ua":"Mozilla/5.0…"}

环境变量：
  LOG_LEVEL          日志级别（DEBUG/INFO/WARNING/ERROR），默认 INFO
  LOG_DIR            日志目录，默认 /app/logs
  LOG_FILE_NAME      应用日志文件名，默认 app.log（worker 用 worker.log，与 web 进程分开写）
  LOG_TO_FILE        是否写文件（0 关闭，交给 docker 收集），默认 1
  LOG_RETENTION_DAYS 轮转日志保留天数（0 表示不清理），默认 30
  EVAL_LOG_VERBOSE   是否输出评分流水线详细日志（0 关闭），默认开启
"""

import contextvars
import json
import logging
import logging.handlers
import os
import sys
import time
from datetime import datetime, timedelta, timezone

# ===== 环境变量 =====
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_DIR = os.environ.get("LOG_DIR", "/app/logs")
LOG_FILE_NAME = os.environ.get("LOG_FILE_NAME", "app.log")
LOG_TO_FILE = os.environ.get("LOG_TO_FILE", "1") != "0"
try:
    LOG_RETENTION_DAYS = int(os.environ.get("LOG_RETENTION_DAYS", "30") or 0)
except (TypeError, ValueError):
    LOG_RETENTION_DAYS = 30
# 是否启用评分流水线详细日志（可通过环境变量 EVAL_LOG_VERBOSE=0 关闭）
_VERBOSE = os.environ.get("EVAL_LOG_VERBOSE", "1") != "0"
# 审计日志文件名（与应用日志同目录，便于一并打包与清理）
AUDIT_FILE_NAME = os.environ.get("AUDIT_FILE_NAME", "audit.log")

# ===== 时间戳统一按北京时间（UTC+8）=====
# 容器默认 UTC，若直接用 datetime.now()，日志时间会比北京时间早 8 小时；
# 这里显式按偏移计算，不受容器 TZ 影响（中国无夏令时）。可用 APP_TZ_OFFSET_HOURS 调整。
try:
    APP_TZ_OFFSET_HOURS = float(os.environ.get("APP_TZ_OFFSET_HOURS", "8") or 8)
except (TypeError, ValueError):
    APP_TZ_OFFSET_HOURS = 8.0


def now_local() -> datetime:
    """当前本地时间（默认北京时间，naive）"""
    return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=APP_TZ_OFFSET_HOURS)

_configured = False
_audit_configured = False

# ===== 请求上下文：request_id 贯穿一次请求的所有日志（含其触发的后台评分任务）=====
_request_id: contextvars.ContextVar = contextvars.ContextVar("request_id", default="")


def set_request_id(rid: str = ""):
    """设置当前上下文的 request_id（返回 token，可用于恢复）"""
    return _request_id.set((rid or "").strip())


def reset_request_id(token) -> None:
    """恢复 request_id（请求结束时调用）"""
    try:
        if token is not None:
            _request_id.reset(token)
    except Exception:
        pass


def get_request_id() -> str:
    """读取当前上下文的 request_id（无则为空字符串）"""
    try:
        return _request_id.get() or ""
    except Exception:
        return ""


class _ContextFilter(logging.Filter):
    """把 request_id 注入每条日志记录（供格式化输出）"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.rid = get_request_id() or "-"
        return True


def _ensure_configured():
    """初始化根日志器（幂等）：控制台 + 滚动文件"""
    global _configured
    if _configured:
        return

    root = logging.getLogger()
    root.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-5s] [rid=%(rid)s] [%(name)s] %(message)s",
        "%Y-%m-%d %H:%M:%S",
    )
    ctx_filter = _ContextFilter()

    # 控制台（docker logs 可见）
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(ctx_filter)
    root.addHandler(console)

    # 滚动文件（持久化，便于事后排查）
    if LOG_TO_FILE:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                os.path.join(LOG_DIR, LOG_FILE_NAME),
                maxBytes=10 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setFormatter(fmt)
            file_handler.addFilter(ctx_filter)
            root.addHandler(file_handler)
        except Exception as e:  # 文件不可写时不阻塞应用
            # 日志系统自身初始化失败时无处可写，只能落到 stderr（仍会被 docker compose logs 收集）
            sys.stderr.write(f"[logging] 文件日志初始化失败: {e}\n")

    # EVAL_LOG_VERBOSE=1 时放开评分流水线（eval.*）的 DEBUG 详细日志；三方库仍按 LOG_LEVEL
    if _VERBOSE:
        logging.getLogger("eval").setLevel(logging.DEBUG)

    _configured = True


def get_logger(name: str = "app") -> logging.Logger:
    """获取命名 logger（自动完成根日志配置）"""
    _ensure_configured()
    return logging.getLogger(name)


def _ensure_audit_configured() -> logging.Logger:
    """初始化审计日志器（独立文件 + 控制台），每行一条 JSON"""
    global _audit_configured
    logger = logging.getLogger("audit")
    if _audit_configured:
        return logger

    _ensure_configured()
    logger.setLevel(logging.INFO)
    logger.propagate = False   # 不重复写进 app.log
    plain = logging.Formatter("%(message)s")

    console = logging.StreamHandler()
    console.setFormatter(plain)
    logger.addHandler(console)

    if LOG_TO_FILE:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.handlers.RotatingFileHandler(
                os.path.join(LOG_DIR, AUDIT_FILE_NAME),
                maxBytes=10 * 1024 * 1024,
                backupCount=10,
                encoding="utf-8",
            )
            handler.setFormatter(plain)
            logger.addHandler(handler)
        except Exception as e:
            sys.stderr.write(f"[logging] 审计日志初始化失败: {e}\n")

    _audit_configured = True
    return logger


def audit_event(action: str, *, kind: str = "event", uid: str = "", username: str = "", role: str = "",
                target: str = "", result: str = "ok", ip: str = "", ua: str = "",
                **extra) -> dict:
    """写一条操作审计日志（JSON 行）

    action   动作名，如 auth.login / score.submit / score.teacher_final / licence.redeem
    uid      操作者用户 ID；username 操作者账号（登录失败场景也记账号）；role 角色
    target   目标对象（会话 ID、用户 ID、卡号、路径等）
    result   结果：ok / fail / HTTP 状态码
    extra    其它需要留痕的字段（如 mode、total、dimensions、task_id）
    """
    record = {
        "ts": now_local().strftime("%Y-%m-%d %H:%M:%S"),
        "rid": get_request_id() or "-",
        "kind": kind,
        "action": action,
        "result": result,
    }
    if uid:
        record["uid"] = uid
    if username:
        record["username"] = username
    if role:
        record["role"] = role
    if target:
        record["target"] = str(target)[:200]
    if ip:
        record["ip"] = ip
    if ua:
        record["ua"] = str(ua)[:120]
    for k, v in (extra or {}).items():
        if v is None or v == "" or v == [] or v == {}:
            continue
        record[k] = v if isinstance(v, (dict, list, int, float, bool)) else str(v)[:500]
    try:
        _ensure_audit_configured().info(json.dumps(record, ensure_ascii=False))
    except Exception as e:  # 审计失败不影响业务
        sys.stderr.write(f"[logging] 审计日志写入失败: {e}\n")
    return record


def cleanup_old_logs() -> int:
    """清理超过保留期的历史日志文件（只动 app.log.* / audit.log.* / worker.log.*）"""
    if LOG_RETENTION_DAYS <= 0 or not LOG_TO_FILE:
        return 0
    cutoff = time.time() - LOG_RETENTION_DAYS * 86400
    removed = 0
    try:
        for name in os.listdir(LOG_DIR):
            if not (name.startswith("app.log") or name.startswith("audit.log") or name.startswith("worker.log")):
                continue
            if "." not in name:      # 正在写的当前文件不删
                continue
            path = os.path.join(LOG_DIR, name)
            try:
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except Exception:
                continue
    except Exception:
        pass
    return removed


# ===================== 评分流水线步骤日志（兼容旧接口） =====================

def log(stage: str, msg: str, level: str = "INFO"):
    """评分流水线步骤日志（统一走 logging，模块名=eval.<stage>）"""
    logger = get_logger(f"eval.{stage}")
    lvl = getattr(logging, level.upper(), logging.INFO)
    logger.log(lvl, msg)


def detail(stage: str, msg: str):
    """详细日志（受 EVAL_LOG_VERBOSE 控制；开启时 eval.* 为 DEBUG 级，能看到这些行）"""
    if _VERBOSE:
        get_logger(f"eval.{stage}").debug(msg)


class EvalTimer:
    """步骤计时上下文管理器

    用法：
        with EvalTimer("grader", "维度A打分") as t:
            result = await model.chat(...)
    """

    def __init__(self, stage: str, label: str = ""):
        self.stage = stage
        self.label = label
        self.elapsed = 0.0
        self._start = 0.0

    def __enter__(self):
        self._start = time.perf_counter()
        if self.label:
            log(self.stage, f"开始: {self.label}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.elapsed = time.perf_counter() - self._start
        if exc_type:
            log(self.stage, f"失败: {self.label} | 耗时={self.elapsed:.2f}s | {exc_type.__name__}: {exc_val}", "ERROR")
        elif self.label:
            log(self.stage, f"完成: {self.label} | 耗时={self.elapsed:.2f}s")
        return False  # 不吞异常


def truncate(text: str, limit: int = 80) -> str:
    """截断文本用于日志摘要（避免日志过长）"""
    if not text:
        return ""
    text = text.replace("\n", " ").strip()
    return text[:limit] + ("..." if len(text) > limit else "")
