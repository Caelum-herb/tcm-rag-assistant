# -*- mode: python ; coding: utf-8 -*-
"""
中医养生智能助手 — PyInstaller 打包配置（修复闪退版）
======================================================
- 入口：launcher.py（用 streamlit run 启动 web_ui.py，避免闪退）
- 模式：单目录分发（onedir），保留控制台窗口
- 资源：config.py / src / data(全部md) / 密钥文件
- 排除：faiss向量库 / 备份 / 缓存 / 日志 / __pycache__ / 大模块(torch/cv2/sklearn)
"""
import os
import glob
from PyInstaller.utils.hooks import collect_submodules, collect_data_files, copy_metadata

PROJECT_ROOT = os.path.abspath('.')
block_cipher = None

# ============================================================
# 隐藏导入
# ============================================================
hiddenimports = [
    # 项目业务模块
    'config', 'main_api', 'web_ui', 'chat', 'auth', 'feedback_db',
    'knowledge_loop', 'file_tracker', 'file_watch',
    'logger', 'secret_crypto', 'encrypt_keys', 'build_bm25', 'build_faiss',
    'cleaner', 'clean_simple',
    'query_rewrite', 'query_rewrite.rewrite_core',
    'external_search', 'external_search.search_api',
    # streamlit CLI
    'streamlit.web', 'streamlit.web.cli',
    # 后端核心（仅写包名，子模块通过 collect_submodules 补全）
    'fastapi', 'starlette', 'pydantic', 'pydantic_core',
    'uvicorn', 'h11', 'httptools',
    # 检索 & 大模型
    'langchain', 'langchain_community', 'langchain_core',
    'faiss', 'dashscope', 'rank_bm25',
    # 工具库
    'dotenv', 'pytesseract', 'PIL', 'fitz',
    'pdfplumber', 'watchdog', 'cryptography',
]

# 自动收集常用大包全部子模块（避免漏装）
for pkg in ['langchain', 'langchain_community', 'langchain_core',
            'streamlit', 'fastapi', 'starlette', 'uvicorn',
            'pydantic', 'dashscope']:
    try:
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass

# ============================================================
# 资源文件打包规则
# ============================================================
datas = [
    ('config.py', '.'),                        # 全局配置
    ('main_api.py', '.'),                       # ✅ FastAPI后端（之前漏了！launcher.py里import main_api.app）
    ('web_ui.py', '.'),                         # Streamlit 前端
    ('src', 'src'),                            # 源码目录
    ('.secure_env', '.'),                       # 加密密钥文件
    ('secret.key', '.'),                        # AES 密钥
    ('requirements.txt', '.'),                  # 留底：源码模式依赖清单
]

# 打包 data 下全部 md 文档（知识库模板）
for md_file in glob.glob(os.path.join(PROJECT_ROOT, 'data', '**', '*.md'), recursive=True):
    rel_dir = os.path.relpath(os.path.dirname(md_file), PROJECT_ROOT)
    datas.append((md_file, rel_dir))

# 收集 streamlit 数据文件（前端静态资源）
for pkg in ['streamlit']:
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

# 收集包元数据（streamlit 运行时需要 importlib.metadata.version）
for pkg in ['streamlit', 'langchain', 'langchain-community', 'langchain-core',
            'dashscope', 'rank-bm25', 'python-dotenv', 'pydantic', 'pydantic-core',
            'pytesseract', 'starlette', 'fastapi', 'uvicorn', 'h11', 'httptools',
            'cryptography', 'faiss-cpu', 'watchdog', 'pdfplumber', 'PyMuPDF']:
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

# ============================================================
# 排除规则：剔除不需要的模块和文件，缩减体积
# ============================================================
excludes = [
    # 不需要的大模块（langchain 间接引入）
    'torch', 'torchvision', 'cv2', 'sklearn',
    'transformers', 'datasets', 'tensorboard',
    # 开发工具
    'tkinter', 'matplotlib', 'pytest', 'unittest', 'sphinx',
    'IPython', 'jedi', 'pygments',
    # AWS/云 SDK
    'botocore', 'boto3',
    # 测试模块
    'numpy.testing', 'pandas.tests',
]

# ============================================================
# Analysis（入口改为 launcher.py）
# ============================================================
a = Analysis(
    ['launcher.py'],
    pathex=[PROJECT_ROOT, os.path.join(PROJECT_ROOT, 'src')],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# ============================================================
# EXE：保留控制台窗口
# ============================================================
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='中医养生智能助手',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,          # 保留控制台用于日志输出
    icon=None,
)

# ============================================================
# COLLECT：单目录分发模式
# ============================================================
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='中医养生智能助手',
)
