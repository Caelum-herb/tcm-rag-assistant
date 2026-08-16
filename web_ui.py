# -*- coding: utf-8 -*-
"""中医养生智能助手 - Streamlit 前端（FastAPI 接口版）
================================================================
底层逻辑全部重构：删除所有本地直接调用 chat、config 模块代码，
全部替换 HTTP 请求对接 FastAPI 接口服务 http://127.0.0.1:8000。
页面布局与视觉风格保持不变，增加管理员密钥权限管控。
"""
import os
import sys
import json
import time
import threading
import webbrowser
from pathlib import Path
from datetime import datetime

import requests
import streamlit as st

# ============================================================
# 路径初始化（兼容 _pkgs 本地依赖目录）
# ============================================================
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
    SRC_DIR = Path(sys._MEIPASS) / "src"
else:
    BASE_DIR = Path(__file__).resolve().parent
    SRC_DIR = BASE_DIR / "src"

_PKGS_DIR = BASE_DIR / "_pkgs"
if _PKGS_DIR.exists() and str(_PKGS_DIR) not in sys.path:
    sys.path.insert(0, str(_PKGS_DIR))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# 修复 Windows 控制台 GBK 下 emoji 输出问题
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# 页面配置必须是第一个 st 调用
st.set_page_config(page_title="中医养生智能助手", layout="wide", page_icon="🌿")

# ============================================================
# 常量定义
# ============================================================
API_BASE = "http://127.0.0.1:8000"
LOCAL_PORT = 8501
LOCAL_URL = f"http://127.0.0.1:{LOCAL_PORT}"
_REQ_PROXIES = {}  # 避免 7897 代理端口错误


# ============================================================
# 自动打开浏览器
# ============================================================
@st.cache_resource
def _auto_open_browser():
    """兜底：服务器首次加载脚本时自动打开浏览器"""
    def _open():
        import time as _t
        _t.sleep(1.0)
        try:
            os.startfile(LOCAL_URL)
        except Exception:
            try:
                webbrowser.open(LOCAL_URL)
            except Exception:
                pass
    threading.Thread(target=_open, daemon=True).start()
    return True


# 终端打印访问信息（仅首次打印）
if not st.session_state.get("_url_printed"):
    print("\n" + "=" * 55)
    print("✅ 中医助手前端服务已启动（FastAPI 接口版）")
    print(f"📌 访问端口：{LOCAL_PORT}")
    print(f"🌐 完整访问地址：{LOCAL_URL}")
    print(f"🔌 后端 API 地址：{API_BASE}")
    print("=" * 55 + "\n")
    st.session_state["_url_printed"] = True

_auto_open_browser()

# 页面顶部固定展示
st.success(f"✅ 前端服务已启动　|　访问端口：{LOCAL_PORT}")
st.info(f"📌 网页访问地址：{LOCAL_URL}　|　🔌 后端API：{API_BASE}")


# ============================================================
# API 客户端函数层（全部 HTTP 请求，不本地 import chat/config）
# ============================================================
def api_chat(query: str, identity: int = 2, history: str = "") -> dict:
    """调用 /api/chat 问答接口，返回 data dict 或 {"error": msg}"""
    try:
        r = requests.post(f"{API_BASE}/api/chat", json={
            "query": query, "identity": identity, "history": history,
        }, timeout=120, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return {"error": data.get("msg", "问答接口异常")}
    except requests.exceptions.ConnectionError:
        return {"error": "无法连接后端 API 服务，请确认 main_api.py 已启动"}
    except Exception as e:
        return {"error": str(e)}


def api_config_get(admin_key: str = "") -> dict | None:
    """调用 /api/config/get 获取参数，可选传 admin_key 校验"""
    try:
        params = {}
        if admin_key:
            params["admin_key"] = admin_key
        r = requests.get(f"{API_BASE}/api/config/get", params=params,
                         timeout=15, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return None
    except Exception:
        return None


def api_config_update(param_name: str, new_value: str, admin_key: str) -> dict:
    """调用 /api/config/update 修改参数（需管理员密钥）"""
    try:
        r = requests.post(f"{API_BASE}/api/config/update", json={
            "param_name": param_name,
            "new_value": new_value,
            "admin_key": admin_key,
        }, timeout=15, proxies=_REQ_PROXIES)
        return r.json()
    except requests.exceptions.ConnectionError:
        return {"code": -1, "msg": "无法连接后端 API 服务"}
    except Exception as e:
        return {"code": -1, "msg": str(e)}


def api_faiss_reload(admin_key: str) -> dict:
    """调用 /api/faiss/reload 重载向量库（需管理员密钥）"""
    try:
        r = requests.post(f"{API_BASE}/api/faiss/reload",
                         params={"admin_key": admin_key},
                         timeout=180, proxies=_REQ_PROXIES)
        return r.json()
    except requests.exceptions.ConnectionError:
        return {"code": -1, "msg": "无法连接后端 API 服务"}
    except Exception as e:
        return {"code": -1, "msg": str(e)}


def api_log_token(limit: int = 50, date: str = "") -> dict | None:
    """调用 /api/log/token 查询 Token 消耗日志"""
    try:
        params = {"limit": limit}
        if date:
            params["date"] = date
        r = requests.get(f"{API_BASE}/api/log/token", params=params,
                        timeout=15, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return None
    except Exception:
        return None


def api_dashboard_stats() -> dict | None:
    """调用 /api/dashboard/stats 获取知识库状态统计"""
    try:
        r = requests.get(f"{API_BASE}/api/dashboard/stats",
                        timeout=10, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return None
    except Exception:
        return None


def api_dashboard_qa(days: int = 7) -> dict | None:
    """调用 /api/dashboard/qa 获取问答数据分析"""
    try:
        r = requests.get(f"{API_BASE}/api/dashboard/qa",
                        params={"days": days}, timeout=10, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return None
    except Exception:
        return None


def api_log_alert_get(limit: int = 50, level: str = "") -> dict | None:
    """调用 /api/log/alert 查询异常告警日志"""
    try:
        params = {"limit": limit}
        if level:
            params["level"] = level
        r = requests.get(f"{API_BASE}/api/log/alert", params=params,
                        timeout=10, proxies=_REQ_PROXIES)
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
        return None
    except Exception:
        return None


def api_log_alert_post(level: str, source: str, message: str, detail: str = "") -> bool:
    """调用 /api/log/alert 持久化异常告警（前端发生异常时调用）"""
    try:
        r = requests.post(f"{API_BASE}/api/log/alert", json={
            "level": level, "source": source, "message": message, "detail": detail,
        }, timeout=5, proxies=_REQ_PROXIES)
        data = r.json()
        return data.get("code") == 0
    except Exception:
        return False


# ============================================================
# session_state 初始化
# ============================================================
if "doctor_chat" not in st.session_state:
    st.session_state.doctor_chat = []
if "public_chat" not in st.session_state:
    st.session_state.public_chat = []
if "chat_window" not in st.session_state:
    st.session_state.chat_window = "大众养生咨询对话"
# 管理员密钥权限管控
if "is_admin" not in st.session_state:
    st.session_state.is_admin = False
if "admin_key" not in st.session_state:
    st.session_state.admin_key = ""
# 打分反馈
if "pending_fb" not in st.session_state:
    st.session_state.pending_fb = None


def _window_to_mode(window: str) -> str:
    return "医师专业模式" if "医师" in window else "大众养生模式"


st.session_state.run_mode = _window_to_mode(st.session_state.chat_window)


# ============================================================
# 新中式水墨国风样式注入（保持原有风格不变）
# ============================================================
def inject_ink_style(is_doctor: bool):
    """根据当前模式注入淡雅水墨国风配色，全页面文字纯黑#000000"""
    if is_doctor:
        bubble_bg, bubble_border, accent = "#eef3f8", "#9cb3c8", "#6b7f99"
    else:
        bubble_bg, bubble_border, accent = "#f5efe6", "#d9c9b8", "#8a7a66"
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: #ffffff;
            background-image:
                radial-gradient(rgba(0,0,0,0.018) 1px, transparent 1px),
                radial-gradient(rgba(0,0,0,0.012) 2px, transparent 2px);
            background-size: 26px 26px, 53px 53px;
            background-position: 0 0, 13px 13px;
            transition: background-color 0.6s ease;
        }}
        html, body, .stApp, .stMarkdown, p, span, li, label, h1, h2, h3, h4 {{
            color: #000000 !important;
        }}
        [data-testid="stChatMessage"] {{
            background-color: {bubble_bg} !important;
            border: 1px solid {bubble_border} !important;
            border-radius: 18px !important;
            box-shadow: none !important;
            transition: background-color 0.6s ease, border-color 0.6s ease !important;
        }}
        [data-testid="stChatMessage"] p,
        [data-testid="stChatMessage"] span,
        [data-testid="stChatMessage"] li {{
            color: #000000 !important;
        }}
        .stButton > button, .stFormSubmitButton > button {{
            border: 1px solid {bubble_border} !important;
            background-color: {bubble_bg} !important;
            color: #000000 !important;
            border-radius: 10px !important;
            box-shadow: none !important;
            transition: all 0.4s ease !important;
        }}
        .stButton > button:hover, .stFormSubmitButton > button:hover {{
            border-color: {accent} !important;
            background-color: #ffffff !important;
        }}
        .streamlit-expanderHeader, details {{
            border: 1px solid {bubble_border} !important;
            border-radius: 10px !important;
            background-color: {bubble_bg} !important;
        }}
        hr, [data-testid="stDivider"] {{
            border-color: {bubble_border} !important;
            border-width: 0.5px !important;
        }}
        .stRadio > div, .stSelectbox > div, .stSlider > div {{
            color: #000000 !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# 评价反馈保存（保留本地文件写入 + feedback_db）
# ============================================================
def save_feedback(question, answer, score, tag, mode):
    """提交评价：写入 feedback.db + auto_fix_record.md 兜底"""
    record_path = BASE_DIR / "data" / "processed" / "auto_fix_record.md"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record = (
        f"\n==== {datetime.now()} 用户反馈 ====\n"
        f"模式：{mode}\n提问：{question}\n回答：{answer}\n"
        f"评分：{score}星\n标签：{tag}\n"
    )
    with open(record_path, "a", encoding="utf-8") as f:
        f.write(record)
    try:
        from feedback_db import save_data
        _w = 1 if tag in ("回答有误", "答非所问") else 0
        save_data(question, answer, s=score, w=_w)
    except Exception as e:
        print(f"【评价入库异常】{e}，已写入md兜底")


# ============================================================
# 侧边栏：管理员密钥 + 分权限调控面板
# ============================================================
with st.sidebar:
    st.markdown("### 🎛 控制台")

    # --- 管理员密钥输入 ---
    _key_input = st.text_input(
        "🔐 管理员密钥",
        type="password",
        value=st.session_state.admin_key,
        placeholder="输入密钥解锁调控面板",
    )

    _col_v1, _col_v2 = st.columns([1, 1])
    with _col_v1:
        if st.button("🔑 校验密钥", use_container_width=True):
            if not _key_input:
                st.warning("请先输入管理员密钥")
            else:
                with st.spinner("正在校验密钥…"):
                    data = api_config_get(admin_key=_key_input)
                    if data and data.get("admin_verified"):
                        st.session_state.is_admin = True
                        st.session_state.admin_key = _key_input
                        st.success("✅ 密钥校验通过，已解锁完整调控面板")
                        time.sleep(0.5)
                        st.rerun()
                    else:
                        st.session_state.is_admin = False
                        st.error("❌ 管理员密钥错误")
    with _col_v2:
        if st.session_state.is_admin:
            if st.button("🚪 退出管理", use_container_width=True):
                st.session_state.is_admin = False
                st.session_state.admin_key = ""
                st.rerun()

    st.divider()

    # --- 分权限展示 ---
    if st.session_state.is_admin:
        st.caption("🛡️ 管理员已认证")

        # ===== 全局参数调控面板 =====
        with st.expander("⚙️ 全局参数调控", expanded=False):
            _cfg_data = api_config_get()
            if _cfg_data and "groups" in _cfg_data:
                _groups = _cfg_data["groups"]
                for _module_name, _params in _groups.items():
                    st.markdown(f"**{_module_name}**")
                    for _item in _params:
                        _col_p, _col_s = st.columns([3, 1])
                        with _col_p:
                            _new_val = st.text_input(
                                f"{_item['display']}",
                                value=_item["value_str"],
                                key=f"param_{_item['param']}",
                            )
                        with _col_s:
                            st.caption(f"({_item['type']})")
                            if st.button("保存", key=f"save_{_item['param']}",
                                        use_container_width=True):
                                _result = api_config_update(
                                    _item["param"], _new_val,
                                    st.session_state.admin_key,
                                )
                                if _result.get("code") == 0:
                                    st.success(f"✅ {_item['display']} 已保存")
                                    time.sleep(0.8)
                                    st.rerun()
                                else:
                                    st.error(f"❌ 保存失败：{_result.get('msg')}")
                    st.divider()
            else:
                st.warning("无法获取配置参数，请确认后端服务已启动")

        # ===== 知识库重载按钮 =====
        with st.expander("🔄 知识库重载", expanded=False):
            st.caption("重新加载 FAISS 向量库 + BM25 关键词库")
            if st.button("▶️ 执行重载", use_container_width=True):
                with st.spinner("正在重载向量库，请稍候…"):
                    _result = api_faiss_reload(st.session_state.admin_key)
                    if _result.get("code") == 0:
                        _info = _result.get("data", {})
                        st.success(
                            f"✅ 向量库重载成功！"
                            f"医师库={_info.get('doctor_db','?')} | "
                            f"养生库={_info.get('public_db','?')} | "
                            f"BM25片段数={_info.get('bm25_chunks','?')}"
                        )
                    else:
                        st.error(f"❌ 重载失败：{_result.get('msg')}")

        # ===== Token 消耗日志统计展示 =====
        with st.expander("📊 Token 消耗日志", expanded=False):
            _token_data = api_log_token(limit=30)
            if _token_data:
                _stats = _token_data.get("stats", {})
                _c1, _c2, _c3 = st.columns(3)
                with _c1:
                    st.metric("总消耗Token", _stats.get("total_tokens", 0))
                with _c2:
                    st.metric("输入Token", _stats.get("prompt_tokens", 0))
                with _c3:
                    st.metric("输出Token", _stats.get("completion_tokens", 0))
                st.divider()
                _log_list = _token_data.get("list", [])
                st.caption(f"最近 {_token_data.get('total', 0)} 条记录：")
                for _item in _log_list:
                    if "query" in _item:
                        st.caption(
                            f"[{_item['time']}] "
                            f"{_item['query'][:35]}… | "
                            f"总计：{_item['total_tokens']}"
                        )
                    elif "raw" in _item:
                        st.caption(_item["raw"][:80])
            else:
                st.caption("暂无日志记录或后端服务未启动")

        # ============================================================
        # 可视化看板（基于现有接口扩展，4 大区块）
        # ============================================================
        st.markdown("#### 📈 可视化看板")

        # ----- 区块1: Token 消耗趋势图 -----
        with st.expander("📉 Token 消耗趋势", expanded=False):
            _t_data = api_log_token(limit=100)
            if _t_data and _t_data.get("list"):
                _rows = [x for x in _t_data["list"] if "query" in x]
                if _rows:
                    import pandas as pd
                    _df = pd.DataFrame([{
                        "time": x["time"],
                        "prompt": x["prompt_tokens"],
                        "completion": x["completion_tokens"],
                        "total": x["total_tokens"],
                    } for x in _rows])
                    _df["time"] = pd.to_datetime(_df["time"])
                    _chart_df = _df.set_index("time")[["prompt", "completion", "total"]]
                    st.line_chart(_chart_df, use_container_width=True)
                    st.caption(f"共 {_df.shape[0]} 条记录，时间范围：{_df['time'].min()} → {_df['time'].max()}")
                else:
                    st.caption("暂无可绘制记录")
            else:
                st.caption("暂无 Token 日志或后端未启动")

        # ----- 区块2: 知识库状态统计 -----
        with st.expander("📚 知识库状态统计", expanded=False):
            _s = api_dashboard_stats()
            if _s:
                _faiss = _s.get("faiss", {})
                _bm25 = _s.get("bm25", {})
                _c1, _c2 = st.columns(2)
                with _c1:
                    st.metric("医师FAISS", "✅ 已加载" if _faiss.get("doctor_loaded") else "❌ 未加载")
                    st.metric("养生FAISS", "✅ 已加载" if _faiss.get("public_loaded") else "❌ 未加载")
                with _c2:
                    st.metric("BM25", "✅ 已加载" if _bm25.get("loaded") else "❌ 未加载")
                    st.metric("BM25片段数", _bm25.get("chunks", 0))
                st.divider()
                st.caption(f"嵌入模型：{_s.get('embedding_model')} (dim={_s.get('embedding_dim')})")
                st.caption(f"检索参数：FAISS_TOP_K={_s.get('faiss_top_k')} | BM25_TOP_K={_s.get('bm25_top_k')}")
                st.caption(f"推理模型：{_s.get('llm_model')} | 环境：{_s.get('run_env')}")
                st.caption(f"启动时间：{_s.get('startup_time')} | 当前：{_s.get('server_time')}")
            else:
                st.caption("无法获取知识库状态，请确认后端已启动")

        # ----- 区块3: 问答数据分析 -----
        with st.expander("💬 问答数据分析", expanded=False):
            _q = api_dashboard_qa(days=7)
            if _q:
                _c1, _c2, _c3 = st.columns(3)
                with _c1:
                    st.metric("问答总数", _q.get("total_qa", 0))
                with _c2:
                    st.metric("平均评分", f"{_q.get('avg_score', 0)} ★")
                with _c3:
                    st.metric("错误标记", _q.get("wrong_count", 0))

                _by_mode = _q.get("by_mode", {})
                if _by_mode:
                    import pandas as pd
                    _mdf = pd.DataFrame([{"mode": k, "count": v} for k, v in _by_mode.items()])
                    st.caption("按模式分布：")
                    st.bar_chart(_mdf.set_index("mode"), use_container_width=True)

                _by_date = _q.get("by_date", [])
                if _by_date:
                    import pandas as pd
                    _ddf = pd.DataFrame(_by_date)
                    st.caption("按日期趋势（近7天）：")
                    st.line_chart(_ddf.set_index("date"), use_container_width=True)
                else:
                    st.caption("近7天无问答数据")

                _by_score = _q.get("by_score", {})
                if _by_score:
                    import pandas as pd
                    _sdf = pd.DataFrame([{"score": k, "count": v} for k, v in _by_score.items()])
                    st.caption("评分分布：")
                    st.bar_chart(_sdf.set_index("score"), use_container_width=True)
            else:
                st.caption("无法获取问答数据，请确认后端已启动")

        # ----- 区块4: 异常告警日志 -----
        with st.expander("🚨 异常告警日志", expanded=False):
            _a = api_log_alert_get(limit=30)
            if _a:
                _lv_count = _a.get("level_count", {})
                if _lv_count:
                    _c1, _c2, _c3, _c4 = st.columns(4)
                    with _c1:
                        st.metric("INFO", _lv_count.get("INFO", 0))
                    with _c2:
                        st.metric("WARN", _lv_count.get("WARN", 0))
                    with _c3:
                        st.metric("ERROR", _lv_count.get("ERROR", 0))
                    with _c4:
                        st.metric("CRITICAL", _lv_count.get("CRITICAL", 0))
                    st.divider()
                _alist = _a.get("list", [])
                st.caption(f"最近 {_a.get('total', 0)} 条告警：")
                for _al in _alist[:15]:
                    if "level" in _al:
                        _emoji = {"INFO": "ℹ️", "WARN": "⚠️", "ERROR": "❌", "CRITICAL": "🚨"}.get(_al["level"], "📌")
                        st.caption(
                            f"{_emoji} [{_al['time']}] {_al['source']} | {_al['message'][:60]}"
                        )
                    elif "raw" in _al:
                        st.caption(_al["raw"][:80])
            else:
                st.caption("暂无告警记录")

    else:
        st.caption("🍵 访客模式")
        st.info(
            "未输入管理员密钥，仅保留问答聊天功能。\n\n"
            "输入正确密钥后解锁：\n"
            "- ⚙️ 全局参数调控\n"
            "- 🔄 知识库重载\n"
            "- 📊 Token 消耗日志\n"
            "- 📈 可视化看板（4大区块）"
        )


# ============================================================
# 顶部标题与国风模式切换（保持原有布局）
# ============================================================
st.markdown(
    "<h3 style='display:inline-block;border-bottom:1px solid #c9b89c;"
    "padding-bottom:6px;color:#000000;'>🎋 中医养生智能助手</h3>",
    unsafe_allow_html=True,
)
st.markdown(
    "<div style='height:1px;background:linear-gradient(to right,transparent,#b9a98c,transparent);"
    "margin:6px 0 14px 0;'></div>",
    unsafe_allow_html=True,
)

# 国风切换按钮
_col_m1, _col_m2 = st.columns([1, 1])
with _col_m1:
    if st.button("🩺 医师专业模式", use_container_width=True):
        st.session_state.chat_window = "医师专业问诊对话"
        st.rerun()
with _col_m2:
    if st.button("🍵 大众养生模式", use_container_width=True):
        st.session_state.chat_window = "大众养生咨询对话"
        st.rerun()

if st.button("🗑 清空当前对话", use_container_width=True):
    if st.session_state.chat_window == "医师专业问诊对话":
        st.session_state.doctor_chat = []
    else:
        st.session_state.public_chat = []
    st.rerun()

# 当前模式标识
mode_emoji = "🩺" if st.session_state.run_mode == "医师专业模式" else "🍵"
st.markdown(
    f"<div style='color:#000000;margin:8px 0;'>"
    f"<span style='border:1px solid #c9b89c;border-radius:14px;padding:3px 12px;'>"
    f"当前模式：{mode_emoji} {st.session_state.run_mode}</span></div>",
    unsafe_allow_html=True,
)


# ============================================================
# 医师模式：方剂查询区（改用 /api/chat 接口）
# ============================================================
if st.session_state.run_mode == "医师专业模式":
    st.subheader("📖 方剂查询工具")
    with st.form("formula_query"):
        med_name = st.text_input("方剂名称", placeholder="例如：四君子汤、六味地黄丸、桂枝汤")
        type_select = st.selectbox(
            "辨证分类",
            ["脾虚湿盛", "肝郁气滞", "气血亏虚", "风寒外感", "肾阳不足", "心脾两虚"],
        )
        submitted = st.form_submit_button("🔍 检索典籍资料")

    if submitted and med_name.strip():
        with st.spinner("正在检索典籍资料…"):
            _query = f"查询方剂《{med_name.strip()}》，辨证分类：{type_select}，请检索典籍资料并给出组成、功效、主治。"
            _result = api_chat(_query, identity=1)
            if "error" not in _result:
                _answer = _result.get("answer", "")
                _sources = _result.get("sources", [])
                if _answer:
                    st.success(f"已检索到与《{med_name.strip()}》相关的典籍资料（辨证：{type_select}）")
                    st.markdown(_answer)
                else:
                    st.warning(f"未检索到《{med_name.strip()}》相关资料")
                if _sources:
                    with st.expander("📄 参考来源文档"):
                        for i, src in enumerate(_sources, 1):
                            st.markdown(f"**片段 {i}**（来源：{src.get('source', '未知')}）")
                            st.caption(src.get("snippet", "")[:200])
            else:
                st.warning(f"检索暂不可用：{_result.get('error')}")
                st.caption(f"已记录查询：《{med_name.strip()}》，辨证类型：{type_select}　参考教材：《方剂学》规划教材")
    elif submitted and not med_name.strip():
        st.warning("请输入方剂名称后再检索")
    st.divider()


# ============================================================
# 双对话窗口切换（保持原有布局）
# ============================================================
st.subheader("💬 咨询对话窗口")

st.radio(
    "选择对话窗口",
    options=["医师专业问诊对话", "大众养生咨询对话"],
    key="chat_window",
    horizontal=True,
    label_visibility="collapsed",
)

st.session_state.run_mode = _window_to_mode(st.session_state.chat_window)

# 当前窗口对应的独立对话历史
is_doctor = st.session_state.chat_window == "医师专业问诊对话"
current_chat = st.session_state.doctor_chat if is_doctor else st.session_state.public_chat

# 注入水墨国风配色
inject_ink_style(is_doctor)

# 渲染当前窗口的独立对话历史
for role, text in current_chat:
    with st.chat_message(role):
        st.write(text)

# 独立输入框
_input_placeholder = (
    "输入医师问诊相关问题…" if is_doctor else "输入养生咨询相关问题…"
)
user_input = st.chat_input(_input_placeholder)
if user_input:
    # 用户消息存入当前窗口
    current_chat.append(("user", user_input))
    with st.chat_message("user"):
        st.write(user_input)

    # 调用 /api/chat 接口
    try:
        identity = 1 if is_doctor else 2
        with st.spinner("AI 思考中…"):
            result = api_chat(user_input, identity)
            if "error" in result:
                reply = f"【接口异常】{result['error']}"
                try:
                    st.toast(f"⚠️ API 接口调用失败：{result['error']}", icon="🚨")
                except Exception:
                    pass
                st.error(f"系统异常告警：API 接口故障。错误：{result['error']}")
                # 持久化异常告警日志
                api_log_alert_post(
                    level="ERROR",
                    source="chat",
                    message=f"API 接口调用失败：{result['error']}",
                    detail=f"query={user_input[:80]} | mode={st.session_state.run_mode}",
                )
            else:
                reply = result.get("answer", "")
                extra = result.get("extra", "")
                if extra:
                    reply += f"\n{extra}"
    except Exception as e:
        if is_doctor:
            reply = f"【医师解析·离线回退】收到提问：{user_input}\n\n（模型调用失败：{e}）"
        else:
            reply = f"【养生科普·离线回退】收到你的问题：{user_input}\n\n（模型调用失败：{e}）"
        try:
            st.toast(f"⚠️ 模型接口调用失败：{e}", icon="🚨")
            st.error(f"系统异常告警：模型/检索接口故障，已切换离线回退。错误：{e}")
        except Exception:
            pass
        # 持久化异常告警日志（模型/检索接口故障）
        api_log_alert_post(
            level="CRITICAL",
            source="chat",
            message=f"模型/检索接口故障，已切换离线回退：{e}",
            detail=f"query={user_input[:80]} | mode={st.session_state.run_mode}",
        )

    current_chat.append(("assistant", reply))
    # 对话持久化
    try:
        from feedback_db import save_conversation
        save_conversation(st.session_state.run_mode, user_input, reply)
    except Exception as e:
        print(f"【对话持久化异常】{e}")
    with st.chat_message("assistant"):
        st.write(reply)

    # 打分反馈
    st.session_state.pending_fb = {
        "q": user_input, "a": reply, "mode": st.session_state.run_mode
    }


# ============================================================
# 打分反馈组件（保持原有布局）
# ============================================================
if st.session_state.pending_fb:
    _fb = st.session_state.pending_fb
    with st.container():
        st.markdown(
            "<div style='border:1px solid #c9b89c;border-radius:14px;padding:12px;"
            "background-color:#faf7f0;'>📝 对本次回答打分（可选）</div>",
            unsafe_allow_html=True,
        )
        _stars = st.select_slider(
            "星级评分",
            options=[1, 2, 3, 4, 5],
            format_func=lambda x: "★" * x + "☆" * (5 - x),
            key="fb_stars",
        )
        _c1, _c2, _c3 = st.columns([1, 1, 1])
        with _c1:
            if st.button("回答有误", key="fb_wrong", use_container_width=True):
                save_feedback(_fb["q"], _fb["a"], _stars, "回答有误", _fb["mode"])
                st.session_state.pending_fb = None
                st.success("已记录反馈")
                st.rerun()
        with _c2:
            if st.button("答非所问", key="fb_off", use_container_width=True):
                save_feedback(_fb["q"], _fb["a"], _stars, "答非所问", _fb["mode"])
                st.session_state.pending_fb = None
                st.success("已记录反馈")
                st.rerun()
        with _c3:
            if st.button("提交评分", key="fb_submit", use_container_width=True):
                save_feedback(_fb["q"], _fb["a"], _stars, "评分", _fb["mode"])
                st.session_state.pending_fb = None
                st.success("已记录评分")
                st.rerun()


# ============================================================
# 图片模块（保持原有布局）
# ============================================================
st.divider()
st.subheader("🖼 典籍参考图示")
try:
    from PIL import Image
    img_path = BASE_DIR / "static" / "book.jpg"
    if img_path.exists():
        img = Image.open(img_path)
        st.image(img, caption="方剂学教材实拍示例", width=750)
    else:
        st.warning(f"提示：在项目目录下新建 static 文件夹并放入 book.jpg 即可展示典籍图（当前查找路径：{img_path}）")
except Exception:
    st.warning("提示：图片加载失败，请检查 static/book.jpg 是否为有效图片文件")


# ============================================================
# 页脚操作提醒（保持原有布局）
# ============================================================
st.divider()
with st.expander("📋 操作提醒（首次使用请展开查看）"):
    st.markdown(
        f"""
- **后端服务**：本前端依赖 FastAPI 后端服务（`main_api.py`），请确认已启动
- **后端地址**：`{API_BASE}`，接口文档：`{API_BASE}/docs`
- **管理员密钥**：在左侧侧边栏输入管理员密钥，校验通过后解锁参数调控、知识库重载、Token日志
- **对话切换**：通过单选按钮在「医师专业问诊对话」与「大众养生咨询对话」间切换，两类对话独立隔离
- **清空对话**：点击「🗑 清空当前对话」按钮仅清空当前选中窗口的记录
- **首次问答**：第一次提问会加载知识库，约需 10-30 秒，请耐心等待
"""
    )
