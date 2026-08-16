# -*- coding: utf-8 -*-
"""
中医养生智能助手 — FastAPI 统一接口封装
========================================
复用现有模块：config.py 全局参数、chat.py（_load_faiss_index / get_answer 逻辑）、
logger.py token 日志模块，不重写底层 RAG 与向量库代码。

接口清单：
  POST   /api/chat            问答接口
  GET    /api/config/get      获取当前全部可调参数
  POST   /api/config/update   修改指定参数并写入 config.py
  POST   /api/faiss/reload    重新加载 FAISS 向量库 + BM25 关键词库
  GET    /api/log/token       查询 Token 消耗日志

规范：
  - CORS 全开，监听 0.0.0.0:8000
  - 服务启动时自动加载向量库
  - 全局异常捕获，杜绝闪退、卡死
  - 所有响应采用统一 JSON 格式：{code, msg, data}
"""
import sys
import os
import re
import json
import traceback
import importlib
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

# ============================================================
# 阶段一：路径初始化 + 密钥注入（必须在 import chat 之前完成）
# ============================================================
_BASE_DIR = Path(__file__).resolve().parent
_SRC_DIR = _BASE_DIR / "src"
_PKGS_DIR = _BASE_DIR / "_pkgs"
# 本地依赖目录（沙箱/权限受限环境下 pip install --target=_pkgs 的产物）
if _PKGS_DIR.exists():
    _pkgs_str = str(_PKGS_DIR)
    if _pkgs_str not in sys.path:
        sys.path.insert(0, _pkgs_str)
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

# 密钥先行：AES 解密注入 os.environ（dashscope/Tongyi 从此读取）
from secret_crypto import init_secrets
init_secrets()

# 修复 Windows 控制台 GBK 下 emoji 输出问题（与 chat.py 一致）
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ============================================================
# 阶段二：导入 FastAPI / Pydantic
# ============================================================
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# ============================================================
# 阶段三：导入现有业务模块（导入即触发向量库加载）
# ============================================================
import config as _config_mod
from config import (
    _EDITABLE_PARAMS, _save_param_to_file, _reload_config,
    get_config_summary, create_all_dirs, ensure_src_in_path,
    FAISS_DOCTOR_INDEX, FAISS_PUBLIC_INDEX, CHUNKS_JSON, SOURCE_JSON,
    EMBEDDING_MODEL, FAISS_TOP_K, BM25_TOP_K, MIN_LOCAL_DOCS,
    MAX_HISTORY_CHAR, RATE_LIMIT_ENABLED, ADMIN_SECRET_KEY,
)
ensure_src_in_path()

from logger import save_token_record, save_alert_record, TOKEN_LOG_FILE, ALERT_LOG_FILE, get_logger
logger = get_logger("fastapi")

# chat 模块导入时会自动完成：密钥读取 → embedding/llm 初始化 → FAISS 加载 → BM25 加载
import chat as _chat_mod

# ============================================================
# 阶段四：FastAPI 应用初始化
# ============================================================
app = FastAPI(
    title="中医养生智能助手 API",
    description="RAG 问答 + 配置管理 + 向量库重载 + Token 日志查询",
    version="1.0.0",
)

# --- CORS 全开 ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 启动时确保目录存在 ---
create_all_dirs()

# ============================================================
# 阶段五：统一响应格式 + 全局异常捕获
# ============================================================
def _ok(data: Any = None, msg: str = "success") -> Dict[str, Any]:
    return {"code": 0, "msg": msg, "data": data}


def _err(code: int, msg: str, data: Any = None) -> Dict[str, Any]:
    return {"code": code, "msg": msg, "data": data}


def _check_admin_key(admin_key: Optional[str]) -> bool:
    """校验管理员密钥是否正确（动态读取 config 最新值，兼容 config reload）。"""
    expected = getattr(_config_mod, "ADMIN_SECRET_KEY", ADMIN_SECRET_KEY)
    return bool(admin_key) and admin_key == expected


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局兜底异常捕获，防止程序闪退与接口挂起。"""
    tb_str = traceback.format_exc()
    logger.error(f"[全局异常] {request.method} {request.url.path}\n{tb_str}")
    # 区分 HTTPException（参数校验等）与未预期异常
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_err(exc.status_code, exc.detail),
        )
    return JSONResponse(
        status_code=500,
        content=_err(500, f"服务内部错误：{str(exc)}", {"trace": tb_str[:500]} if _config_mod.IS_DEV else None),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=_err(exc.status_code, exc.detail),
    )


# ============================================================
# 阶段六：向量库 / BM25 重载工具函数
# ============================================================
def _reload_vector_resources() -> Dict[str, Any]:
    """复用 chat._load_faiss_index 重新加载 FAISS + BM25。
    修改 chat 模块的全局 doctor_db / public_db / bm25_retriever 等引用。
    """
    import numpy as np
    from rank_bm25 import BM25Okapi

    info = {}

    # --- FAISS 重载 ---
    emb = _chat_mod.embedding
    logger.info("[重载] 开始加载医师 FAISS 向量库...")
    _chat_mod.doctor_db = _chat_mod._load_faiss_index(FAISS_DOCTOR_INDEX, emb)
    info["doctor_db"] = "ok"
    logger.info("[重载] 医师 FAISS 向量库加载完成")

    logger.info("[重载] 开始加载养生 FAISS 向量库...")
    _chat_mod.public_db = _chat_mod._load_faiss_index(FAISS_PUBLIC_INDEX, emb)
    info["public_db"] = "ok"
    logger.info("[重载] 养生 FAISS 向量库加载完成")

    # --- BM25 + chunks/source 重载 ---
    logger.info("[重载] 开始加载 BM25 关键词库...")
    with open(str(CHUNKS_JSON), "r", encoding="utf-8") as f:
        _chat_mod.all_chunk_texts = json.load(f)
    with open(str(SOURCE_JSON), "r", encoding="utf-8") as f:
        _chat_mod.source_map = json.load(f)
    tokenized_corpus = [t.split() for t in _chat_mod.all_chunk_texts]
    _chat_mod.bm25_retriever = BM25Okapi(tokenized_corpus)
    info["bm25_chunks"] = len(_chat_mod.all_chunk_texts)
    logger.info(f"[重载] BM25 关键词库加载完成，片段数：{len(_chat_mod.all_chunk_texts)}")

    # --- 同步：把 config 最新参数刷回 chat 模块全局变量 ---
    # chat 用 from config import X 做了值拷贝，config 更新后需要手动同步
    _sync_config_to_chat()

    info["time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return info


def _sync_config_to_chat():
    """config.reload 后，把 chat 模块使用的全局配置变量同步更新。"""
    import config as c
    # chat.py 里直接 import 的变量列表（需与 chat.py 顶部 import 保持一致）
    for name in [
        "IS_DEV", "LLM_MODEL", "EMBEDDING_MODEL",
        "BASE_DIR", "FAISS_DOCTOR_INDEX", "FAISS_PUBLIC_INDEX", "CHUNKS_JSON", "SOURCE_JSON",
        "DAY_MAX_CALL", "CALL_LOG_FILE", "RATE_LIMIT_ENABLED", "MAX_HISTORY_CHAR",
        "MIN_LOCAL_DOCS", "FAISS_TOP_K", "BM25_TOP_K", "ADMIN_SECRET_KEY",
    ]:
        if hasattr(c, name) and hasattr(_chat_mod, name):
            setattr(_chat_mod, name, getattr(c, name))


# ============================================================
# 阶段七：Pydantic 请求模型
# ============================================================
class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000, description="用户问题")
    identity: int = Field(2, ge=1, le=2, description="1=医师专业模式 2=普通养生模式")
    history: Optional[str] = Field("", description="对话历史，换行分隔，为空则无上下文")


class ConfigUpdateRequest(BaseModel):
    param_name: str = Field(..., description="参数名，如 LLM_TEMPERATURE")
    new_value: str = Field(..., description="新值的字符串表示，会按参数类型转换")
    admin_key: Optional[str] = Field("", description="管理员密钥（高危操作必填）")


class TokenLogQuery(BaseModel):
    limit: int = Field(50, ge=1, le=500, description="返回最近 N 条")


# ============================================================
# 阶段八：API 接口实现
# ============================================================

# ---------- 健康检查 ----------
@app.get("/", tags=["基础"])
async def root():
    return _ok({
        "service": "中医养生智能助手 API",
        "version": "1.0.0",
        "startup_time": getattr(app.state, "startup_time", None),
        "summary": get_config_summary().splitlines(),
    })


@app.get("/health", tags=["基础"])
async def health():
    return _ok({"status": "ok"})


# ---------- 1. /api/chat 问答接口 ----------
@app.post("/api/chat", tags=["核心功能"])
async def api_chat(req: ChatRequest):
    # 1) 限流检查（与 chat.py 主入口一致）
    if RATE_LIMIT_ENABLED:
        ok_call, msg = _chat_mod.check_call_limit()
        if not ok_call:
            return _err(429, msg)

    # 2) 对话历史截断（MAX_HISTORY_CHAR 来自 config）
    history_text = req.history or ""
    if len(history_text) > MAX_HISTORY_CHAR:
        history_text = history_text[-MAX_HISTORY_CHAR:]

    # 3) 构造问答链并执行
    qa_chain, used_llm = _chat_mod.get_qa_chain(req.identity, history_text)
    res = qa_chain.invoke({"query": req.query})
    answer_content = res.get("result", "")

    # 4) Token 消耗记录（复用 logger.save_token_record）
    p_tok = c_tok = t_tok = 0
    try:
        usage = getattr(used_llm, "last_token_usage", None)
        if isinstance(usage, dict):
            p_tok = usage.get("input_tokens", 0) or usage.get("prompt_tokens", 0)
            c_tok = usage.get("output_tokens", 0) or usage.get("completion_tokens", 0)
            t_tok = usage.get("total_tokens", (p_tok or 0) + (c_tok or 0))
        elif usage is not None:
            p_tok = getattr(usage, "input_tokens", 0) or 0
            c_tok = getattr(usage, "output_tokens", 0) or 0
            t_tok = getattr(usage, "total_tokens", (p_tok or 0) + (c_tok or 0)) or 0
        p_tok, c_tok, t_tok = int(p_tok or 0), int(c_tok or 0), int(t_tok or 0)
        save_token_record(req.query, p_tok, c_tok, t_tok)
    except Exception as tok_err:
        logger.warning(f"Token 记录写入失败：{tok_err}")

    # 5) 提取来源文档 / 问诊提示
    retrieve_docs = getattr(_chat_mod.dual_retrieve, "last_docs", [])
    tip_text = ""
    source_set = set()
    sources = []
    for doc in retrieve_docs:
        _src = doc.metadata.get("source", "未知来源")
        if isinstance(_src, dict):
            _src = _src.get("book", str(_src))
        source_set.add(_src)
        snippet = doc.page_content[:120].replace("\n", " ")
        if doc.page_content.startswith("【问诊补充提示】"):
            tip_text = doc.page_content.replace("【问诊补充提示】", "").strip()
        else:
            sources.append({"source": _src, "snippet": snippet})

    final_answer = answer_content
    extra = ""
    if tip_text:
        extra += f"\n\n补充问诊：{tip_text}"
    if source_set:
        extra += f"\n\n【参考资料文档】：{'、'.join(list(source_set))}"

    return _ok({
        "answer": final_answer,
        "extra": extra.strip(),
        "tip": tip_text,
        "sources": sources,
        "tokens": {
            "prompt": p_tok,
            "completion": c_tok,
            "total": t_tok,
        },
        "identity": req.identity,
    })


# ---------- 2. /api/config/get 获取参数 ----------
@app.get("/api/config/get", tags=["配置管理"])
async def api_config_get(admin_key: Optional[str] = None):
    """按模块分组返回全部可调参数的当前值与类型信息。
    可选传 admin_key 参数，返回 admin_verified 字段供前端校验密钥。
    """
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for display, name, ptype, module in _EDITABLE_PARAMS:
        val = getattr(_config_mod, name, None)
        groups.setdefault(module, []).append({
            "param": name,
            "display": display,
            "type": ptype,
            "value": val,
            "value_str": str(val),
        })
    # 密钥校验结果（不泄露密钥本身，仅返回布尔）
    admin_verified = _check_admin_key(admin_key) if admin_key else False
    return _ok({
        "groups": groups,
        "summary": get_config_summary(),
        "base_dir": str(_config_mod.BASE_DIR),
        "run_env": _config_mod.RUN_ENV,
        "admin_verified": admin_verified,
    })


# ---------- 3. /api/config/update 修改参数（高危，需管理员密钥）----------
@app.post("/api/config/update", tags=["配置管理"])
async def api_config_update(req: ConfigUpdateRequest):
    # 密钥校验
    if not _check_admin_key(req.admin_key):
        return _err(403, "无权限：管理员密钥错误或缺失")
    # 校验参数是否在可调注册表中
    type_map = {name: ptype for _, name, ptype, _ in _EDITABLE_PARAMS}
    if req.param_name not in type_map:
        return _err(400, f"参数 {req.param_name} 不可调或不存在")

    ptype = type_map[req.param_name]

    # 1) 写入 config.py 文件
    ok, msg = _save_param_to_file(req.param_name, req.new_value, ptype)
    if not ok:
        return _err(400, msg)

    # 2) 重新加载 config 模块（让本进程读取生效）
    _reload_config()
    importlib.reload(_config_mod)

    # 3) 同步刷新 chat 模块的全局配置引用
    _sync_config_to_chat()

    # 4) 返回写入后的值
    new_val = getattr(_config_mod, req.param_name, None)
    logger.info(f"[配置更新] {req.param_name} = {new_val}")
    return _ok({
        "param": req.param_name,
        "new_value": new_val,
        "write_msg": msg,
    })


# ---------- 4. /api/faiss/reload 重载向量库（高危，需管理员密钥）----------
@app.post("/api/faiss/reload", tags=["知识库管理"])
async def api_faiss_reload(admin_key: str = ""):
    # 密钥校验（通过 query 参数传入：/api/faiss/reload?admin_key=xxx）
    if not _check_admin_key(admin_key):
        return _err(403, "无权限：管理员密钥错误或缺失")
    try:
        info = _reload_vector_resources()
        logger.info(f"[向量库重载] 完成：{info}")
        return _ok(info, "向量库重载成功")
    except Exception as e:
        tb = traceback.format_exc()
        logger.error(f"[向量库重载失败]\n{tb}")
        return _err(500, f"向量库重载失败：{str(e)}", {"trace": tb[:800]})


# ---------- 5. /api/log/token 查询 Token 消耗日志 ----------
@app.get("/api/log/token", tags=["日志查询"])
async def api_log_token(limit: int = 50, date: Optional[str] = None):
    """
    查询 Token 消耗日志
    - limit: 返回最近 N 条（默认 50，最大 500）
    - date: 可选，指定日期 YYYY-MM-DD 过滤
    """
    limit = max(1, min(500, limit))
    log_file = Path(TOKEN_LOG_FILE)
    if not log_file.exists():
        return _ok({"total": 0, "list": [], "log_file": str(log_file)}, "日志文件不存在")

    try:
        text = log_file.read_text(encoding="utf-8")
    except Exception as e:
        return _err(500, f"读取日志失败：{e}")

    lines = [ln for ln in text.splitlines() if ln.strip()]
    # 日期过滤
    if date:
        lines = [ln for ln in lines if date in ln]
    # 取最近 N 条，按时间倒序
    lines = lines[-limit:]
    lines.reverse()

    # 解析：[时间] 提问：xxx | 输入token：n | 输出token：n | 总消耗：n
    parsed = []
    total_prompt = total_comp = total_sum = 0
    pat = re.compile(
        r"^\[(?P<time>[^\]]+)\]\s*提问：(?P<query>.*?)\s*\|\s*输入token：(?P<p>\d+)\s*\|\s*输出token：(?P<c>\d+)\s*\|\s*总消耗：(?P<t>\d+)$"
    )
    for ln in lines:
        m = pat.match(ln)
        if m:
            p = int(m.group("p"))
            c = int(m.group("c"))
            t = int(m.group("t"))
            total_prompt += p
            total_comp += c
            total_sum += t
            parsed.append({
                "time": m.group("time"),
                "query": m.group("query"),
                "prompt_tokens": p,
                "completion_tokens": c,
                "total_tokens": t,
            })
        else:
            parsed.append({"raw": ln})

    return _ok({
        "total": len(parsed),
        "list": parsed,
        "stats": {
            "prompt_tokens": total_prompt,
            "completion_tokens": total_comp,
            "total_tokens": total_sum,
        },
        "log_file": str(log_file),
    })


# ---------- 6. /api/dashboard/stats 知识库状态统计 ----------
@app.get("/api/dashboard/stats", tags=["可视化看板"])
async def api_dashboard_stats():
    """返回知识库运行状态统计：FAISS 库存在性、BM25 片段数、embedding 模型、最近重载时间。"""
    try:
        doctor_ok = getattr(_chat_mod, "doctor_db", None) is not None
        public_ok = getattr(_chat_mod, "public_db", None) is not None
        bm25_ok = getattr(_chat_mod, "bm25_retriever", None) is not None
        bm25_chunks = len(getattr(_chat_mod, "all_chunk_texts", []) or [])
        source_count = len(getattr(_chat_mod, "source_map", {}) or {})

        # FAISS 索引文件大小
        def _fsize(p):
            try:
                return Path(p).stat().st_size if Path(p).exists() else 0
            except Exception:
                return 0

        return _ok({
            "faiss": {
                "doctor_loaded": doctor_ok,
                "public_loaded": public_ok,
                "doctor_index_size": _fsize(FAISS_DOCTOR_INDEX),
                "public_index_size": _fsize(FAISS_PUBLIC_INDEX),
            },
            "bm25": {
                "loaded": bm25_ok,
                "chunks": bm25_chunks,
                "source_count": source_count,
            },
            "embedding_model": EMBEDDING_MODEL,
            "embedding_dim": _config_mod.EMBEDDING_DIM,
            "faiss_top_k": _config_mod.FAISS_TOP_K,
            "bm25_top_k": _config_mod.BM25_TOP_K,
            "min_local_docs": _config_mod.MIN_LOCAL_DOCS,
            "run_env": _config_mod.RUN_ENV,
            "llm_model": _config_mod.LLM_MODEL,
            "startup_time": getattr(app.state, "startup_time", None),
            "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    except Exception as e:
        logger.error(f"[dashboard/stats] {e}")
        return _err(500, f"统计失败：{e}")


# ---------- 7. /api/dashboard/qa 问答数据分析 ----------
@app.get("/api/dashboard/qa", tags=["可视化看板"])
async def api_dashboard_qa(days: int = 7):
    """从 feedback.db 读取问答与评分数据，返回按模式/日期/评分分布的统计。
    - days: 统计最近 N 天（默认7）
    """
    try:
        import sqlite3
        db_path = str(_config_mod.FEEDBACK_DB)
        if not Path(db_path).exists():
            return _ok({"total_qa": 0, "by_mode": {}, "by_date": [], "by_score": {}, "avg_score": 0},
                       "feedback.db 不存在")

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        # 问答总数 + 按模式分布
        rows = cur.execute(
            "SELECT mode, COUNT(*) FROM conversations GROUP BY mode"
        ).fetchall()
        by_mode = {r[0]: r[1] for r in rows}
        total_qa = sum(by_mode.values())

        # 按日期分布（最近 days 天）
        date_rows = cur.execute(
            "SELECT substr(create_time,1,10) as d, COUNT(*) FROM conversations "
            "WHERE create_time >= date('now', ?) GROUP BY d ORDER BY d",
            (f"-{int(days)} day",),
        ).fetchall()
        by_date = [{"date": r[0], "count": r[1]} for r in date_rows]

        # 评分分布 + 平均分
        score_rows = cur.execute(
            "SELECT score, COUNT(*) FROM feedback GROUP BY score"
        ).fetchall()
        by_score = {str(r[0]): r[1] for r in score_rows}
        avg_row = cur.execute("SELECT AVG(score) FROM feedback WHERE score IS NOT NULL").fetchone()
        avg_score = round(avg_row[0], 2) if avg_row and avg_row[0] else 0

        # 错误标记数
        wrong_row = cur.execute(
            "SELECT COUNT(*) FROM feedback WHERE mark_wrong=1"
        ).fetchone()
        wrong_count = wrong_row[0] if wrong_row else 0

        conn.close()

        return _ok({
            "total_qa": total_qa,
            "by_mode": by_mode,
            "by_date": by_date,
            "by_score": by_score,
            "avg_score": avg_score,
            "wrong_count": wrong_count,
            "days": days,
        })
    except Exception as e:
        logger.error(f"[dashboard/qa] {e}")
        return _err(500, f"问答统计失败：{e}")


# ---------- 8. /api/log/alert 异常告警日志查询/写入 ----------
class AlertRequest(BaseModel):
    level: str = Field("WARN", description="告警级别 INFO/WARN/ERROR/CRITICAL")
    source: str = Field(..., description="触发来源 chat/reload/dashboard/web")
    message: str = Field(..., description="告警简要信息")
    detail: Optional[str] = Field("", description="可选详细堆栈")


@app.get("/api/log/alert", tags=["日志查询"])
async def api_log_alert_get(limit: int = 50, level: Optional[str] = None):
    """查询持久化异常告警日志（按时间倒序）。
    - limit: 返回最近 N 条
    - level: 可选级别过滤 INFO/WARN/ERROR/CRITICAL
    """
    limit = max(1, min(500, limit))
    log_file = Path(ALERT_LOG_FILE)
    if not log_file.exists():
        return _ok({"total": 0, "list": [], "log_file": str(log_file)}, "告警日志文件不存在")

    try:
        text = log_file.read_text(encoding="utf-8")
    except Exception as e:
        return _err(500, f"读取告警日志失败：{e}")

    lines = [ln for ln in text.splitlines() if ln.strip()]
    if level:
        lines = [ln for ln in lines if f"| {level} |" in ln]
    lines = lines[-limit:]
    lines.reverse()

    # 简单解析：[时间] | LEVEL | source=xxx | msg=xxx | detail=xxx
    parsed = []
    pat = re.compile(
        r"^\[(?P<time>[^\]]+)\]\s*\|\s*(?P<level>\w+)\s*\|\s*source=(?P<source>[^|]+?)\s*\|\s*msg=(?P<msg>.*?)(?:\s*\|\s*detail=(?P<detail>.*))?$"
    )
    for ln in lines:
        m = pat.match(ln)
        if m:
            parsed.append({
                "time": m.group("time"),
                "level": m.group("level"),
                "source": m.group("source"),
                "message": m.group("msg"),
                "detail": m.group("detail") or "",
            })
        else:
            parsed.append({"raw": ln})

    # 按级别聚合统计
    level_count = {}
    for p in parsed:
        lv = p.get("level", "UNKNOWN")
        level_count[lv] = level_count.get(lv, 0) + 1

    return _ok({
        "total": len(parsed),
        "list": parsed,
        "level_count": level_count,
        "log_file": str(log_file),
    })


@app.post("/api/log/alert", tags=["日志查询"])
async def api_log_alert_post(req: AlertRequest):
    """前端/外部写入异常告警日志（持久化到 alert.log）。"""
    try:
        save_alert_record(req.level, req.source, req.message, req.detail or "")
        return _ok({"written": True}, "告警已持久化")
    except Exception as e:
        logger.error(f"[log/alert POST] {e}")
        return _err(500, f"告警写入失败：{e}")


# ============================================================
# 阶段九：启动事件
# ============================================================
@app.on_event("startup")
async def _on_startup():
    app.state.startup_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    logger.info("=" * 50)
    logger.info("中医养生智能助手 FastAPI 服务启动")
    logger.info(f"启动时间：{app.state.startup_time}")
    logger.info(f"项目根：{_config_mod.BASE_DIR}")
    # 若 chat 模块导入时向量库加载失败（未抛异常已兜底），此处再做一次自检
    doctor_ok = getattr(_chat_mod, "doctor_db", None) is not None
    public_ok = getattr(_chat_mod, "public_db", None) is not None
    bm25_ok = getattr(_chat_mod, "bm25_retriever", None) is not None
    logger.info(f"向量库状态：医师库={doctor_ok} 养生库={public_ok} BM25={bm25_ok}")
    logger.info("=" * 50)


# ============================================================
# 阶段十：入口（uvicorn 启动）
# ============================================================
if __name__ == "__main__":
    import uvicorn
    logger.info(f"启动 uvicorn：host=0.0.0.0  port=8000")
    # 不使用 reload=True，避免双重初始化向量库
    uvicorn.run(
        "main_api:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        workers=1,
        log_level="info",
    )
