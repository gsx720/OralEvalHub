"""Few-shot 黄金样本库 + 向量检索

混合存储：
- few_shot/cases.jsonl：文本持久化（每行一个 JSON 案例）
- Chroma 向量库：按维度建 4 个 collection，检索相似历史案例

优雅降级：若 chromadb 未安装或初始化失败，检索返回空列表，不影响评分流程。
"""

import os
import json
import logging
import threading
import time
import uuid
from datetime import datetime
from typing import Optional
from services.eval_logger import log

_log = logging.getLogger(__name__)

# 路径优先环境变量（适配 Docker 卷挂载 / Cython 编译后环境）
# 默认回退到项目根目录下的 few_shot/，保证本地开发行为不变
_DEFAULT_FEW_SHOT_DIR = os.path.join(os.path.dirname(__file__), "..", "few_shot")
FEW_SHOT_DIR = os.getenv("FEW_SHOT_DIR", _DEFAULT_FEW_SHOT_DIR)
CASES_FILE = os.path.join(FEW_SHOT_DIR, "cases.jsonl")
CHROMA_DIR = os.path.join(FEW_SHOT_DIR, "chroma_db")

# 维度集合
DIMENSIONS = ["A", "B1", "B2", "C"]

# Chroma 客户端懒加载
_chroma_client = None
_chroma_available: Optional[bool] = None

# ===== 关键：向量库操作一律加超时，绝不阻塞请求 =====
# 教训（2026-10-15 线上实测）：Chroma 默认的词向量模型（all-MiniLM-L6-v2）第一次用会去
# S3 下载约 90MB，这台机器出口慢，下载要十几分钟。此前「在线批改」在请求里同步插入向量库，
# 结果每个提交都卡到 nginx 超时，前端一直转圈、接口 504。
# 现在：向量库操作放进线程带超时（默认 8 秒），超时就降级（写文件 / 线性扫描），
# 并把向量库标记为"暂时不可用"冷却一段时间，避免每次请求都白等。
_VECTOR_TIMEOUT = float(os.getenv("FEW_SHOT_VECTOR_TIMEOUT", "8"))
_VECTOR_COOLDOWN = float(os.getenv("FEW_SHOT_VECTOR_COOLDOWN", "900"))
# 预热/补录是后台任务，不在请求链路上，可以慢慢来（首次加载模型要几十秒）
_PREWARM_TIMEOUT = float(os.getenv("FEW_SHOT_PREWARM_TIMEOUT", "300"))
# 向量检索总开关。小机器（2 核 2G）建议关掉：Chroma 默认词向量模型要占几百 MB 内存，
# web + 2 个 worker 一起加载会把小机器压到换页；关掉后检索自动降级为文本线性扫描，
# 黄金样本的增删查照旧（cases.jsonl 照写）。
_VECTOR_ENABLED = str(os.getenv("FEW_SHOT_VECTOR_ENABLED", "1")).strip().lower() not in ("0", "false", "no")
# 预热只在需要它的进程里做（web 进程负责批改；worker 默认关，避免三份模型同时驻留）
_PREWARM_ENABLED = str(os.getenv("FEW_SHOT_PREWARM", "1")).strip().lower() not in ("0", "false", "no")
_degraded_until = 0.0
_prewarming = False


def _vector_ready() -> bool:
    if not _VECTOR_ENABLED:
        return False
    return time.time() >= _degraded_until


def _mark_degraded(reason: str):
    global _degraded_until
    _degraded_until = time.time() + _VECTOR_COOLDOWN
    _log.warning(f"向量库暂时降级 {int(_VECTOR_COOLDOWN)} 秒：{reason}")


def _call_with_timeout(fn, label: str, timeout: float = None, mark_degraded: bool = True):
    """在执行线程里跑 fn，超时就不等了。返回 (结果, 是否超时)。"""
    box = {}

    def runner():
        try:
            box["value"] = fn()
        except Exception as e:      # 向量库任何异常都不该影响评分/批改
            box["error"] = e

    th = threading.Thread(target=runner, daemon=True)
    th.start()
    limit = _VECTOR_TIMEOUT if timeout is None else timeout
    th.join(limit)
    if th.is_alive():
        if mark_degraded:
            _mark_degraded(f"{label} 超过 {limit:g}s 未返回（多半在下载词向量模型）")
        else:
            _log.warning(f"{label} 超过 {limit:g}s 未返回（后台补录，不影响使用）")
        return None, True
    if "error" in box:
        _log.warning(f"{label} 失败（已降级）: {box['error']}")
        return None, False
    return box.get("value"), False


def prewarm():
    """后台预热词向量模型：让慢下载发生在启动时，而不是用户点「批改」的时候

    启动时调用一次；下载失败/太慢都不影响任何功能（检索会自动走文本降级）。
    """
    global _prewarming, _degraded_until
    if not _VECTOR_ENABLED or not _PREWARM_ENABLED:
        _log.info("[few_shot] 向量库预热已跳过（FEW_SHOT_VECTOR_ENABLED/FEW_SHOT_PREWARM 关闭）")
        return
    if _prewarming:
        return
    _prewarming = True

    def job():
        global _degraded_until
        try:
            # 预热期间先把向量库标记为降级：请求走文本降级，绝不和预热抢着下载模型
            _degraded_until = time.time() + 600
            from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
            ef = ONNXMiniLM_L6_V2()
            started = time.time()
            ef(["预热"])
            _reindex_from_file()
            _degraded_until = 0.0
            _log.info(f"[few_shot] 词向量模型预热完成，用时 {time.time() - started:.0f}s")
        except Exception as e:
            _mark_degraded(f"预热失败: {e}")

    threading.Thread(target=job, daemon=True).start()


def _reindex_from_file():
    """把 cases.jsonl 里还没进向量库的案例补进去（预热期间新增的案例靠它补票）"""
    cases = list_cases(limit=0)
    if not cases:
        return
    by_dim = {}
    for case in cases:
        dim = case.get("dimension") or ""
        if dim not in DIMENSIONS:
            continue
        by_dim.setdefault(dim, []).append(case)
    for dim, items in by_dim.items():
        collection = _get_collection(dim)
        if collection is None:
            continue
        ids, docs, metas = [], [], []
        for case in items:
            text = "\n".join([(case.get("transcript_part1") or "").strip(),
                              (case.get("transcript_part2") or "").strip(),
                              (case.get("transcript_part3") or "").strip()]).strip("\n")
            ids.append(case.get("id") or "")
            docs.append(text)
            metas.append({
                "dimension": dim,
                "judge_score": case.get("judge_score"),
                "judge_comment": (case.get("judge_comment") or "")[:200],
                "transcript_preview": text[:120],
            })

        def _do_upsert(collection=collection, ids=ids, docs=docs, metas=metas):
            return collection.upsert(ids=ids, documents=docs, metadatas=metas)

        # 后台补录用长超时，且不触发"降级冷却"（那是给请求链路用的保护）
        _call_with_timeout(_do_upsert, f"补录向量（{dim}）",
                           timeout=_PREWARM_TIMEOUT, mark_degraded=False)
    _log.info(f"[few_shot] 向量库补录完成，共 {len(cases)} 条案例")


def _get_client():
    """获取 Chroma 客户端（懒加载，失败标记不可用）"""
    global _chroma_client, _chroma_available
    if _chroma_available is False:
        return None
    if _chroma_client is not None:
        return _chroma_client
    try:
        import chromadb
        os.makedirs(CHROMA_DIR, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
        _chroma_available = True
        return _chroma_client
    except ImportError:
        _log.warning("chromadb 未安装，Few-shot 检索降级为线性扫描")
        _chroma_available = False
        return None
    except Exception as e:
        _log.warning(f"Chroma 初始化失败，降级为线性扫描: {e}")
        _chroma_available = False
        return None


def _get_collection(dim: str):
    """获取某维度的 collection（不存在则创建）"""
    client = _get_client()
    if client is None:
        return None
    try:
        return client.get_or_create_collection(
            name=f"few_shot_{dim}",
            metadata={"hnsw:space": "cosine"}
        )
    except Exception as e:
        _log.warning(f"获取 collection few_shot_{dim} 失败: {e}")
        return None


def _transcript_to_text(transcript_parts: dict) -> str:
    """把转写文本拼成检索用的纯文本"""
    parts = []
    for key in ("part1", "part2", "part3"):
        text = (transcript_parts.get(key) or "").strip()
        if text:
            parts.append(text)
    return "\n".join(parts)


def _transcript_preview(transcript_parts: dict, limit: int = 150) -> str:
    """生成转写文本摘要（注入 Few-shot Prompt 用）"""
    text = _transcript_to_text(transcript_parts)
    return text[:limit] + ("..." if len(text) > limit else "")


def add_case(dimension: str, transcript_parts: dict, image_desc: str,
             ai_original_score: int, judge_score: int, judge_comment: str,
             revision_reason: str = "", case_id: str = None) -> str:
    """添加一个黄金样本案例

    同步写入 cases.jsonl + Chroma 向量库。
    返回 case_id。
    """
    case_id = case_id or f"case_{uuid.uuid4().hex[:12]}"
    case = {
        "id": case_id,
        "dimension": dimension,
        "transcript_part1": transcript_parts.get("part1", ""),
        "transcript_part2": transcript_parts.get("part2", ""),
        "transcript_part3": transcript_parts.get("part3", ""),
        "image_desc": image_desc or "",
        "ai_original_score": ai_original_score,
        "judge_score": judge_score,
        "judge_comment": judge_comment,
        "revision_reason": revision_reason,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }

    # 1. 追加到 cases.jsonl
    try:
        os.makedirs(os.path.dirname(CASES_FILE), exist_ok=True)
        with open(CASES_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    except Exception as e:
        _log.warning(f"写入 cases.jsonl 失败: {e}")

    # 2. 插入 Chroma
    if _vector_ready():
        collection = _get_collection(dimension)
        if collection is not None:
            doc_text = _transcript_to_text(transcript_parts)
            meta = {
                "dimension": dimension,
                "judge_score": judge_score,
                "judge_comment": judge_comment[:200],
                "transcript_preview": doc_text[:120],
            }

            def _do_add():
                return collection.add(ids=[case_id], documents=[doc_text], metadatas=[meta])

            # 带超时：插不进去也只是少一条向量（cases.jsonl 已经写好了），绝不卡住请求
            _call_with_timeout(_do_add, f"插入 Chroma（{dimension}）")

    log("few_shot", f"案例已添加 | id={case_id} | 维度={dimension} | 评委评分={judge_score} | 原AI评分={ai_original_score}")
    return case_id


def retrieve_similar(dimension: str, transcript_parts: dict = None,
                     query_text: str = None, top_k: int = 2) -> list[dict]:
    """检索某维度相似历史案例

    优先用 Chroma 向量检索；降级为从 cases.jsonl 线性扫描取最近 top_k 条。
    返回 [{"dimension","judge_score","judge_comment","transcript_preview","id"}]
    """
    query = query_text or (transcript_parts and _transcript_to_text(transcript_parts)) or ""
    if not query.strip():
        log("few_shot", f"维度 {dimension} 检索跳过（查询文本为空）")
        return []

    # 优先向量检索
    if _vector_ready():
        collection = _get_collection(dimension)
        if collection is not None:
            count, timed_out = _call_with_timeout(collection.count, f"向量库计数（{dimension}）")
            if timed_out:
                return _linear_scan(dimension, top_k)
            if count:
                results, timed_out = _call_with_timeout(
                    lambda: collection.query(query_texts=[query],
                                             n_results=min(top_k, count)),
                    f"向量检索（{dimension}）")
                if timed_out:
                    return _linear_scan(dimension, top_k)
                if not results:
                    return _linear_scan(dimension, top_k)
                cases = []
                for i, doc_id in enumerate(results.get("ids", [[]])[0]):
                    meta = results.get("metadatas", [[]])[0][i]
                    cases.append({
                        "id": doc_id,
                        "dimension": dimension,
                        "judge_score": meta.get("judge_score"),
                        "judge_comment": meta.get("judge_comment", ""),
                        "transcript_preview": meta.get("transcript_preview", ""),
                    })
                log("few_shot", f"维度 {dimension} 向量检索命中 {len(cases)}/{count} 条")
                return cases
            else:
                log("few_shot", f"维度 {dimension} 向量库为空（冷启动）")

    # 降级：从 cases.jsonl 线性扫描，取该维度最近 top_k 条
    return _linear_scan(dimension, top_k)


def _linear_scan(dimension: str, top_k: int) -> list[dict]:
    """从 cases.jsonl 线性扫描，返回最近 top_k 条（无相似度计算）"""
    if not os.path.exists(CASES_FILE):
        return []
    cases = []
    try:
        with open(CASES_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    case = json.loads(line)
                    if case.get("dimension") != dimension:
                        continue
                    preview = (case.get("transcript_part1", "") +
                               case.get("transcript_part2", "") +
                               case.get("transcript_part3", ""))[:120]
                    cases.append({
                        "id": case.get("id", ""),
                        "dimension": dimension,
                        "judge_score": case.get("judge_score"),
                        "judge_comment": case.get("judge_comment", ""),
                        "transcript_preview": preview,
                    })
                except Exception:
                    continue
    except Exception as e:
        _log.warning(f"线性扫描失败: {e}")
        return []
    # 取最近 top_k 条（cases.jsonl 是追加的，末尾最新）
    return cases[-top_k:]


def list_cases(dimension: str = None, limit: int = 100) -> list[dict]:
    """列出案例（管理用）"""
    if not os.path.exists(CASES_FILE):
        return []
    cases = []
    try:
        with open(CASES_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    case = json.loads(line)
                    if dimension and case.get("dimension") != dimension:
                        continue
                    cases.append(case)
                except Exception:
                    continue
    except Exception:
        return []
    return cases[-limit:] if limit else cases


def delete_case(case_id: str) -> bool:
    """删除案例（从 Chroma 和 cases.jsonl 同步删除）"""
    # 从 Chroma 删除（需遍历所有维度 collection）
    client = _get_client()
    if client is not None:
        for dim in DIMENSIONS:
            try:
                coll = _get_collection(dim)
                if coll is not None:
                    coll.delete(ids=[case_id])
            except Exception:
                pass

    # 从 cases.jsonl 删除（重写文件）
    if not os.path.exists(CASES_FILE):
        return False
    try:
        kept = []
        deleted = False
        with open(CASES_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    case = json.loads(line)
                    if case.get("id") == case_id:
                        deleted = True
                        continue
                    kept.append(line)
                except Exception:
                    continue
        if deleted:
            with open(CASES_FILE, "w", encoding="utf-8") as f:
                for line in kept:
                    f.write(line + "\n")
        return deleted
    except Exception as e:
        _log.warning(f"删除案例失败: {e}")
        return False


def count_cases(dimension: str = None) -> int:
    """统计案例数"""
    return len(list_cases(dimension=dimension, limit=0))


def batch_import(cases: list[dict]) -> dict:
    """批量导入黄金样本案例（用于冷启动）

    每个案例格式：
    {
        "dimension": "A",
        "transcript_part1": "考生第1部分文本...",
        "transcript_part2": "考生第2部分文本...",
        "transcript_part3": "考生第3部分文本...",
        "image_desc": "图片描述（B1维度需要）",
        "ai_original_score": 7,
        "judge_score": 8,
        "judge_comment": "评委评语",
        "revision_reason": "修正理由"
    }

    返回 {"total": N, "success": M, "failed": K, "errors": [...]}
    """
    total = len(cases)
    success = 0
    errors = []
    for i, case in enumerate(cases):
        try:
            dim = (case.get("dimension") or "").strip()
            if dim not in DIMENSIONS:
                errors.append(f"案例{i+1}: 维度 '{dim}' 无效，必须是 A/B1/B2/C 之一")
                continue
            transcript_parts = {
                "part1": case.get("transcript_part1", ""),
                "part2": case.get("transcript_part2", ""),
                "part3": case.get("transcript_part3", ""),
            }
            add_case(
                dimension=dim,
                transcript_parts=transcript_parts,
                image_desc=case.get("image_desc", ""),
                ai_original_score=case.get("ai_original_score", 0),
                judge_score=case.get("judge_score", 0),
                judge_comment=case.get("judge_comment", ""),
                revision_reason=case.get("revision_reason", ""),
            )
            success += 1
        except Exception as e:
            errors.append(f"案例{i+1}: {e}")
    return {"total": total, "success": success, "failed": total - success, "errors": errors}


def is_chroma_available() -> bool:
    """检查 Chroma 向量库是否可用（供前端展示检索模式）"""
    return _get_client() is not None
