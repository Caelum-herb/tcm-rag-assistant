# -*- coding: utf-8 -*-
"""
全局配置文件 + 交互式参数调控控制台面板 — 中医养生智能助手
================================================================
五大模块：运行环境 / 大模型推理 / 项目全路径 / 向量库配置 / 日志管控
路径全部用 Path 自动拼接，兼容任意启动位置（cwd 无关）。
密钥仍由 secret_crypto.py 的 init_secrets() 注入进程内存，本文件不存储密钥。

用法：
  python config.py              启动交互式参数调控面板
  python config.py --test       运行配置自测
  python config.py --show       仅打印当前配置
"""
import os
import re
import sys
import json
from pathlib import Path
from datetime import datetime

# ============================================================
# 模块一：运行环境
# ============================================================
RUN_ENV = os.getenv("RUN_ENV", "dev")        # dev=开发 / prod=商用
IS_DEV = (RUN_ENV == "dev")
IS_PROD = (RUN_ENV == "prod")

# 日志总开关
DEBUG_LOG_ENABLED = True                   # 开发调试日志总开关（检索/改写等中间过程）
TOKEN_LOG_ENABLED = True                    # Token 消耗统计日志总开关
VERBOSE_RETRIEVE = IS_DEV                    # 打印 FAISS/BM25 检索中间结果
VERBOSE_TOKEN = IS_DEV                       # 打印每轮 Token 消耗
VERBOSE_REWRITE = IS_DEV                     # 打印 query 改写过程

# 限流
RATE_LIMIT_ENABLED = IS_PROD                 # prod 强制限流，dev 不限
DAY_MAX_CALL = 200                           # 每日最大问答调用次数

# 对话上下文
MAX_HISTORY_CHAR = 1800                     # 对话历史截断长度（字符数）
MAX_HISTORY_TURNS = 10                       # 上下文记忆窗口数量（轮数）

# 检索阈值
MIN_LOCAL_DOCS = 2                           # 本地文档数 < 此值时触发联网搜索
LOW_SCORE_THRESHOLD = 2                      # 低分样本判定阈值（score <= 此值视为低分）
LOW_SCORE_VIEW_THRESHOLD = 3                 # 管理员面板查看低分样本阈值

# 管理员密钥（高危接口操作校验，可通过面板修改）
# 优先从加密密钥仓 .secure_env 读取 ADMIN_SECRET_KEY，没有则回退环境变量，最后用占位默认值
# 正式部署务必运行：python src/encrypt_keys.py 写入 ADMIN_SECRET_KEY 到 .secure_env
def _load_admin_key() -> str:
    try:
        import importlib.util as _ilu
        _sc_path = Path(__file__).resolve().parent / "src" / "secret_crypto.py"
        if _sc_path.exists():
            _spec = _ilu.spec_from_file_location("_secret_crypto_mod", str(_sc_path))
            _sc_mod = _ilu.module_from_spec(_spec)
            _spec.loader.exec_module(_sc_mod)
            _val = _sc_mod.get_secret("ADMIN_SECRET_KEY")
            if _val:
                return _val
    except Exception:
        pass
    return os.getenv("ADMIN_SECRET_KEY", "tcm-admin-changeme")

ADMIN_SECRET_KEY = _load_admin_key()
del _load_admin_key

# ============================================================
# 模块二：大模型推理参数
# ============================================================
# 推理模型：dev=qwen-flash（免费）/ prod=qwen-plus（更高质量）
LLM_MODEL = "qwen-flash" if IS_DEV else "qwen-plus"
LLM_TEMPERATURE = 0.35                        # 低温保证回答稳定
LLM_MAX_TOKENS = 500                         # 回答最大长度

# Query 改写模型
REWRITE_MODEL = "qwen-flash"
REWRITE_TEMPERATURE = 0.0                    # 改写需确定性输出

# 联网搜索模型
SEARCH_MODEL = "qwen-flash"

# 向量模型
EMBEDDING_MODEL = "text-embedding-v1"
EMBEDDING_DIM = 1536

# 文本切分
CHUNK_SIZE_PROF = 280                        # 医师专业库切分长度
CHUNK_SIZE_PUBLIC = 450                      # 大众养生库切分长度
EMBED_BATCH_SIZE = 50                        # 批量嵌入大小
EMBED_BATCH_INTERVAL = 0.5                   # 批次间隔秒数

# 混合检索参数
FAISS_TOP_K = 3                              # FAISS 召回数量
BM25_TOP_K = 3                               # BM25 召回数量
FAISS_WEIGHT = 1.0                           # FAISS 向量检索权重（预留融合用）
BM25_WEIGHT = 1.0                            # BM25 关键词检索权重（预留融合用）

# Jina 重排
JINA_RERANK_MODEL = "jina-reranker-v2-base-multilingual"
JINA_TIMEOUT = 15                            # Jina API 请求超时秒数

# ============================================================
# 模块三：项目全路径（Path 自动拼接，cwd 无关）
# ============================================================
# PyInstaller 打包后：exe 所在目录（faiss_store 等外部资源在此）
# 源码运行：config.py 所在目录
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

# 数据目录
DATA_DIR = BASE_DIR / "data"
DATA_RAW = DATA_DIR / "raw"
DATA_PROCESSED = DATA_DIR / "processed"
DATA_TMP = DATA_DIR / "tmp"
CACHE_DIR = BASE_DIR / "cache"               # 缓存目录

# 日志目录
LOGS_DIR = BASE_DIR / "logs"
TOKEN_LOG_DIR = LOGS_DIR / "token_log"
ERROR_LOG_DIR = LOGS_DIR / "error_log"
RUN_LOGS_DIR = BASE_DIR / "run_logs"

# 向量库与备份
FAISS_STORE = BASE_DIR / "faiss_store"
VECTOR_BACKUP = BASE_DIR / "vector_backup"

# 数据库
DB_DIR = BASE_DIR / "db"
FEEDBACK_DB = BASE_DIR / "src" / "feedback.db"
AUTH_DB = BASE_DIR / "src" / "auth.db"

# 源码与密钥
SRC_DIR = BASE_DIR / "src"
SECURE_ENV = BASE_DIR / ".secure_env"
SECRET_KEY_FILE = BASE_DIR / "secret.key"

# ============================================================
# 模块四：向量库配置
# ============================================================
FAISS_DOCTOR_INDEX = FAISS_STORE / "doctor_index"
FAISS_PUBLIC_INDEX = FAISS_STORE / "public_index"
CHUNKS_JSON = FAISS_STORE / "chunks_data.json"
SOURCE_JSON = FAISS_STORE / "source_data.json"

PROF_FILES = ["方剂.md", "中医诊断学.md"]
PUBLIC_FILES = ["中医体质.md", "中医养生学.md"]
LOW_SCORE_PREFIX = "low_score_"
BACKUP_KEEP_COUNT = 10

# ============================================================
# 模块五：日志管控与派生路径
# ============================================================
TOKEN_LOG_FILE = TOKEN_LOG_DIR / "token_cost.log"
CALL_LOG_FILE = RUN_LOGS_DIR / "token_record.json"
APP_LOG_FILE = RUN_LOGS_DIR / "app.log"
INIT_ERROR_LOG = ERROR_LOG_DIR / "init_error.log"
FILE_TRACKER_JSON = SRC_DIR / "file_tracker.json"

# Web 服务
WEB_PORT = 8501
WEB_HOST = "127.0.0.1"

# 所有需要创建的目录
ALL_DIRS = [
    DATA_DIR, DATA_RAW, DATA_PROCESSED, DATA_TMP, CACHE_DIR,
    LOGS_DIR, TOKEN_LOG_DIR, ERROR_LOG_DIR, RUN_LOGS_DIR,
    FAISS_STORE, VECTOR_BACKUP, DB_DIR, SRC_DIR,
]


# ============================================================
# 工具函数
# ============================================================
def create_all_dirs() -> dict:
    """一键创建配置内定义的所有项目目录。"""
    created, skipped, failed = [], [], []
    for d in ALL_DIRS:
        try:
            if d.exists() and d.is_dir():
                skipped.append(str(d))
            else:
                d.mkdir(parents=True, exist_ok=True)
                created.append(str(d)) if d.exists() else failed.append(str(d))
        except Exception as e:
            failed.append(f"{d} ({e})")
    return {"created": created, "skipped": skipped, "failed": failed, "total": len(ALL_DIRS)}


def ensure_src_in_path():
    """确保 src 目录在 sys.path 中。"""
    src_str = str(SRC_DIR)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)


def get_config_summary() -> str:
    """返回配置摘要字符串。"""
    return "\n".join([
        f"运行环境：{RUN_ENV} ({'开发调试' if IS_DEV else '商用生产'})",
        f"推理模型：{LLM_MODEL} (temp={LLM_TEMPERATURE}, max_tokens={LLM_MAX_TOKENS})",
        f"向量模型：{EMBEDDING_MODEL} (dim={EMBEDDING_DIM})",
        f"限流：{'开启' if RATE_LIMIT_ENABLED else '关闭'} (上限{DAY_MAX_CALL}/天)",
        f"检索参数：FAISS_TOP_K={FAISS_TOP_K}, BM25_TOP_K={BM25_TOP_K}",
        f"低分阈值：{LOW_SCORE_THRESHOLD} | 联网触发：<{MIN_LOCAL_DOCS}文档",
        f"项目根：{BASE_DIR}",
        f"向量库：{FAISS_STORE}",
    ])


# ============================================================
# 交互式参数调控控制台面板
# ============================================================
# 可调参数注册表：(显示名, 参数名, 类型, 模块)
_EDITABLE_PARAMS = [
    # 大模型推理
    ("推理模型标识",           "LLM_MODEL",            "str",  "大模型推理"),
    ("生成温度",               "LLM_TEMPERATURE",       "float","大模型推理"),
    ("单次输出最大长度",        "LLM_MAX_TOKENS",        "int",  "大模型推理"),
    ("上下文记忆窗口轮数",     "MAX_HISTORY_TURNS",     "int",  "大模型推理"),
    ("上下文记忆字符截断",     "MAX_HISTORY_CHAR",      "int",  "大模型推理"),
    ("每日接口调用上限",        "DAY_MAX_CALL",          "int",  "大模型推理"),
    # Query改写与搜索
    ("改写模型标识",           "REWRITE_MODEL",         "str",  "大模型推理"),
    ("改写温度",               "REWRITE_TEMPERATURE",   "float","大模型推理"),
    ("联网搜索模型",           "SEARCH_MODEL",          "str",  "大模型推理"),
    # 向量与切分
    ("向量模型标识",           "EMBEDDING_MODEL",       "str",  "大模型推理"),
    ("向量维度",               "EMBEDDING_DIM",         "int",  "大模型推理"),
    ("医师库切分长度",         "CHUNK_SIZE_PROF",       "int",  "大模型推理"),
    ("养生库切分长度",         "CHUNK_SIZE_PUBLIC",     "int",  "大模型推理"),
    ("批量嵌入大小",           "EMBED_BATCH_SIZE",      "int",  "大模型推理"),
    ("批量嵌入间隔秒数",       "EMBED_BATCH_INTERVAL",  "float","大模型推理"),
    # 知识库检索
    ("FAISS召回文档数",        "FAISS_TOP_K",           "int",  "知识库检索"),
    ("BM25召回文档数",         "BM25_TOP_K",            "int",  "知识库检索"),
    ("FAISS向量检索权重",       "FAISS_WEIGHT",          "float","知识库检索"),
    ("BM25关键词检索权重",      "BM25_WEIGHT",           "float","知识库检索"),
    ("低分样本判定阈值",        "LOW_SCORE_THRESHOLD",   "int",  "知识库检索"),
    ("管理员低分查看阈值",     "LOW_SCORE_VIEW_THRESHOLD","int",  "知识库检索"),
    ("联网搜索触发文档数",     "MIN_LOCAL_DOCS",        "int",  "知识库检索"),
    ("Jina重排模型",           "JINA_RERANK_MODEL",     "str",  "知识库检索"),
    ("Jina请求超时秒数",       "JINA_TIMEOUT",          "int",  "知识库检索"),
    # 运行环境与限流
    ("运行环境",               "RUN_ENV",               "str",  "运行环境"),
    ("限流总开关",             "RATE_LIMIT_ENABLED",    "bool", "运行环境"),
    ("备份保留数量",           "BACKUP_KEEP_COUNT",      "int",  "运行环境"),
    ("管理员密钥",             "ADMIN_SECRET_KEY",       "str",  "运行环境"),
    # 日志管控
    ("开发调试日志总开关",      "DEBUG_LOG_ENABLED",     "bool", "日志管控"),
    ("Token消耗统计日志总开关", "TOKEN_LOG_ENABLED",      "bool", "日志管控"),
    ("检索日志开关",           "VERBOSE_RETRIEVE",      "bool", "日志管控"),
    ("Token日志开关",          "VERBOSE_TOKEN",         "bool", "日志管控"),
    ("改写日志开关",           "VERBOSE_REWRITE",       "bool", "日志管控"),
    # Web服务
    ("Web服务端口",            "WEB_PORT",              "int",  "Web服务"),
    ("Web服务主机",            "WEB_HOST",              "str",  "Web服务"),
    # 文件存储（只读展示，路径类不通过面板修改）
]

_MODULES = ["大模型推理", "知识库检索", "运行环境", "日志管控", "Web服务", "文件存储"]


def _read_current_value(param_name: str):
    """从当前模块全局变量读取参数当前值。"""
    return globals().get(param_name, "<未定义>")


def _save_param_to_file(param_name: str, new_value_str: str, value_type: str) -> tuple:
    """修改 config.py 文件中的参数值（正则匹配行并替换）。"""
    config_path = Path(__file__).resolve()
    try:
        content = config_path.read_text(encoding="utf-8")
    except Exception as e:
        return False, f"读取文件失败：{e}"

    # 构造新值的字面量
    if value_type == "str":
        new_literal = f'"{new_value_str}"'
    elif value_type == "bool":
        val = new_value_str.strip().lower() in ("1", "true", "是", "开", "on")
        new_literal = "True" if val else "False"
    elif value_type == "int":
        new_literal = str(int(new_value_str))
    elif value_type == "float":
        new_literal = str(float(new_value_str))
    else:
        return False, f"不支持的类型：{value_type}"

    # 正则匹配 PARAM_NAME = old_value  (可能有行尾注释)
    pattern = rf'^({param_name}\s*=\s*)[^\s#]+'
    if not re.search(pattern, content, re.MULTILINE):
        return False, f"未在文件中找到参数 {param_name}"
    new_content = re.sub(pattern, rf'\g<1>{new_literal}', content, count=1, flags=re.MULTILINE)
    if new_content == content:
        return False, "替换后内容无变化"

    config_path.write_text(new_content, encoding="utf-8")
    return True, f"已写入 {param_name} = {new_literal}"


def _reload_config():
    """重新加载 config 模块使修改生效。"""
    import importlib
    if "config" in sys.modules:
        importlib.reload(sys.modules["config"])


def _show_module_params(module_name: str):
    """显示某模块下全部参数当前值。"""
    print(f"\n{'='*55}")
    print(f"  {module_name}")
    print(f"{'='*55}")
    params = [(d, n, t) for d, n, t, m in _EDITABLE_PARAMS if m == module_name]
    if module_name == "文件存储":
        # 文件存储模块只读展示
        store_items = [
            ("知识库文档目录", str(DATA_PROCESSED)),
            ("向量库备份目录", str(VECTOR_BACKUP)),
            ("缓存目录", str(CACHE_DIR)),
            ("问答评分数据库", str(FEEDBACK_DB)),
            ("认证数据库", str(AUTH_DB)),
            ("Token日志文件", str(TOKEN_LOG_FILE)),
            ("向量库根目录", str(FAISS_STORE)),
        ]
        for i, (name, val) in enumerate(store_items, 1):
            print(f"  {i:>2}. {name}")
            print(f"      → {val}")
        print(f"  （文件存储参数为只读，请直接编辑 config.py）")
        return
    for i, (display, name, ptype) in enumerate(params, 1):
        val = _read_current_value(name)
        print(f"  {i:>2}. {display}  [{val}]")
        print(f"      参数名: {name}  类型: {ptype}")


def interactive_panel():
    """交互式参数调控控制台主循环。"""
    print("\n" + "=" * 55)
    print("       交互式参数调控控制台面板")
    print("=" * 55)
    print(get_config_summary())

    while True:
        print("\n" + "-" * 55)
        print("  模块列表：")
        for i, m in enumerate(_MODULES, 1):
            print(f"    {i}. {m}")
        print(f"    0. 运行配置自测")
        print(f"    q. 退出面板")
        choice = input("\n请选择模块编号：").strip()

        if choice == "q":
            print("退出面板。")
            break
        if choice == "0":
            _run_self_test()
            continue
        if not choice.isdigit() or int(choice) < 1 or int(choice) > len(_MODULES):
            print("无效输入，请重选。")
            continue

        module_name = _MODULES[int(choice) - 1]
        _show_module_params(module_name)

        if module_name == "文件存储":
            input("\n按回车返回主菜单…")
            continue

        # 选择要修改的参数
        params = [(d, n, t) for d, n, t, m in _EDITABLE_PARAMS if m == module_name]
        sub_choice = input(f"\n输入要修改的参数编号（1-{len(params)}，回车返回）：").strip()
        if not sub_choice:
            continue
        if not sub_choice.isdigit() or int(sub_choice) < 1 or int(sub_choice) > len(params):
            print("无效编号。")
            continue

        display, param_name, ptype = params[int(sub_choice) - 1]
        current = _read_current_value(param_name)
        print(f"\n当前值：{param_name} = {current}")
        hint = {"str": "输入字符串", "int": "输入整数", "float": "输入小数", "bool": "输入 True/False"}[ptype]
        new_val = input(f"请输入新值（{hint}，回车取消）：").strip()
        if not new_val:
            print("已取消。")
            continue

        ok, msg = _save_param_to_file(param_name, new_val, ptype)
        if ok:
            print(f"✅ {msg}")
            # 重新加载使当前进程生效
            _reload_config()
            # 重新显示模块参数
            _show_module_params(module_name)
        else:
            print(f"❌ {msg}")


def _run_self_test():
    """配置自测流程。"""
    print("\n" + "=" * 55)
    print("  config.py 配置自测")
    print("=" * 55)
    print(get_config_summary())
    print("\n----- 目录创建测试 -----")
    result = create_all_dirs()
    print(f"总数：{result['total']} | 新建：{len(result['created'])} | "
          f"跳过：{len(result['skipped'])} | 失败：{len(result['failed'])}")
    for d in result["failed"]:
        print(f"  [失败] {d}")
    print("\n----- 路径有效性验证 -----")
    checks = [
        ("BASE_DIR", BASE_DIR, True), ("SRC_DIR", SRC_DIR, True),
        ("FAISS_STORE", FAISS_STORE, True), ("CHUNKS_JSON", CHUNKS_JSON, False),
        ("FEEDBACK_DB", FEEDBACK_DB, False), ("CACHE_DIR", CACHE_DIR, True),
    ]
    all_ok = True
    for name, path, must_exist in checks:
        exists = path.exists()
        ok = (not must_exist or exists)
        if not ok:
            all_ok = False
        print(f"  [{'OK' if ok else 'MISSING'}] {name} = {path} [{'存在' if exists else '不存在'}]")
    print("\n----- 可调参数检查 -----")
    for display, name, ptype, module in _EDITABLE_PARAMS:
        val = _read_current_value(name)
        print(f"  [{module}] {display} = {val}  ({name}, {ptype})")
    print("\n----- sys.path 注入测试 -----")
    ensure_src_in_path()
    print(f"  src in sys.path: {str(SRC_DIR) in sys.path}")
    print("\n" + "=" * 55)
    print("✅ 自测完成" + ("，全部通过" if all_ok else "（有缺失项）"))
    print("=" * 55)


# ============================================================
# 入口
# ============================================================
if __name__ == "__main__":
    args = sys.argv[1:]
    if "--test" in args:
        _run_self_test()
    elif "--show" in args:
        print(get_config_summary())
    else:
        interactive_panel()
