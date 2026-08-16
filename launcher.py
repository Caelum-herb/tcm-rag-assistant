# -*- coding: utf-8 -*-
"""
启动器入口 — 方案一exe专用
同时拉起两个服务：
  【后端线程】uvicorn 跑 FastAPI(main_api.py:app) -> 0.0.0.0:8000
  【主线程】  streamlit run web_ui.py -> :8501

PyInstaller onedir 模式打包时，资源在 sys._MEIPASS/_internal。
解决：web_ui.py 硬编码连 127.0.0.1:8000，必须先起 FastAPI 再起 Streamlit
否则前端全部接口请求失败（管理员解锁/问答/看板全挂）
"""
import os
import sys
import time
import threading

# ============================================================
# 【关键修复】PyInstaller 冻结环境下强制预加载核心依赖
# 若不加：线程内 import main_api -> from fastapi import ... 会报
# "ModuleNotFoundError: No module named 'fastapi'"，即使 fastapi 已在 dist 中
# 原因：子线程创建时，某些 .pyd 扩展模块还未注册到 sys.modules
# ============================================================
import fastapi
import fastapi.responses
import fastapi.middleware
import fastapi.middleware.cors
import uvicorn
import uvicorn.config
import uvicorn.server
import uvicorn.loops.auto
import uvicorn.protocols.http.auto
import uvicorn.protocols.websockets.auto
import pydantic


def _get_base_dir():
    """返回运行时根目录。PyInstaller onedir -> sys._MEIPASS（即 dist/.../_internal/）"""
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    else:
        return os.path.dirname(os.path.abspath(__file__))


def _ensure_pythonpath(base_dir):
    """冻结环境下把 _internal 和 _internal/src 加到 sys.path，保证 import 成功"""
    src_dir = os.path.join(base_dir, 'src')
    for p in [base_dir, src_dir]:
        if p not in sys.path:
            sys.path.insert(0, p)
    # cwd 临时切到 base_dir，保证 main_api.py 内部的相对路径(如 faiss_store/)
    # 全部生成在 exe 同级目录（不是 _internal/），用户数据随exe走
    os.chdir(os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else base_dir)


def _start_fastapi_backend():
    """线程内启动 uvicorn 跑 FastAPI，端口8000"""
    try:
        import uvicorn
        # main_api.py 顶层有 @app.on_event("startup") 会自动加载向量库
        from main_api import app  # type: ignore

        config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=8000,
            log_level="info",
            access_log=True,
            loop="asyncio",
        )
        server = uvicorn.Server(config)
        print("[启动器] FastAPI后端启动中 -> http://0.0.0.0:8000", flush=True)
        server.run()
    except Exception as e:
        import traceback
        print(f"[致命] FastAPI后端启动失败：{e}", flush=True)
        traceback.print_exc()
        # 后端挂了前端也没用，整个退出
        os._exit(1)


def _wait_backend_ready(timeout_sec: int = 240):
    """等健康接口 /health 返回200，再启动Streamlit，避免前端先打开全是连接错误"""
    import urllib.request
    url = "http://127.0.0.1:8000/health"
    start = time.time()
    print("[启动器] 等待FastAPI就绪（向量库首次加载最长3-4分钟）...", flush=True)
    while time.time() - start < timeout_sec:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                if r.status == 200:
                    print(f"[启动器] ✅ FastAPI就绪（耗时 {int(time.time() - start)} 秒）", flush=True)
                    return True
        except Exception:
            pass
        time.sleep(3)
    print(f"[警告] {timeout_sec}秒后端仍未就绪，强行启动前端（可能首屏报错）", flush=True)
    return False


def _start_streamlit_frontend(base_dir: str):
    """主线程启动 Streamlit 面板，端口8501"""
    web_ui_path = os.path.join(base_dir, 'web_ui.py')
    if not os.path.exists(web_ui_path):
        print(f'[错误] 找不到 web_ui.py：{web_ui_path}')
        input('按回车键退出...')
        sys.exit(1)

    # 构造 streamlit run 参数（用 streamlit CLI 启动，确保打包时的 streamlit.web.cli 链路）
    sys.argv = [
        'streamlit', 'run', web_ui_path,
        '--global.developmentMode=false',
        '--server.headless=true',
        '--server.port=8501',
        '--server.address=0.0.0.0',
        '--browser.gatherUsageStats=false',
        # 打包时 logger 可能会尝试向 _internal/ 写文件但只读，这里告诉 Streamlit 目录
        f'--logger.level=info',
    ]

    print("[启动器] Streamlit面板启动中 -> http://127.0.0.1:8501", flush=True)
    try:
        from streamlit.web import cli as stcli
        sys.exit(stcli.main())
    except ImportError as e:
        print(f'[错误] Streamlit 模块缺失：{e}')
        input('按回车键退出...')
        sys.exit(1)
    except Exception as e:
        print(f'[运行异常] {e}')
        input('按回车键退出...')
        sys.exit(1)


def main():
    base_dir = _get_base_dir()
    _ensure_pythonpath(base_dir)

    print("=" * 64, flush=True)
    print("   中医养生智能助手 - EXE单进程双服务启动器", flush=True)
    print(f"   运行目录（资源）: {base_dir}", flush=True)
    print(f"   运行目录（用户数据）: {os.getcwd()}", flush=True)
    print("=" * 64, flush=True)

    # 1) 后台线程启动 FastAPI（端口8000）
    backend_thread = threading.Thread(target=_start_fastapi_backend, name="FastAPI-Server", daemon=True)
    backend_thread.start()

    # 2) 等后端完全就绪（含首次自动构建向量库）
    _wait_backend_ready()

    # 3) 主线程启动 Streamlit（阻塞直到用户关窗口）
    _start_streamlit_frontend(base_dir)


if __name__ == '__main__':
    main()
