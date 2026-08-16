@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

title 中医养生智能助手 - FastAPI API 服务启动脚本

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "!ROOT!"

echo ================================================
echo    中医养生智能助手 - FastAPI API 服务启动
echo ================================================
echo.
echo 项目根目录：!ROOT!
echo.

echo [步骤1] 检查 Python 环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未检测到 Python 环境
    echo 请先安装 Python 3.8+ 并添加到系统 PATH
    pause
    exit /b 1
)
for /f "tokens=*" %%v in ('python --version 2^>^&1') do set "PY_VER=%%v"
echo [通过] Python 环境：!PY_VER!
echo.

echo [步骤2] 检查并创建项目目录...
python -c "from config import create_all_dirs; r=create_all_dirs(); print('目录总数:%s | 新建:%s | 跳过:%s | 失败:%s' % (r['total'],len(r['created']),len(r['skipped']),len(r['failed'])))"
if %errorlevel% neq 0 (
    echo [警告] 目录创建脚本执行异常，继续尝试启动服务...
)
echo.

echo [步骤3] 检查核心依赖 fastapi / uvicorn...
REM 本地依赖目录兼容：若 _pkgs 存在，优先加入 PYTHONPATH（沙箱/权限受限环境 pip --target 产物）
set "PKGS_DIR=!ROOT!\_pkgs"
if exist "!PKGS_DIR!\fastapi\__init__.py" (
    set "PYTHONPATH=!PKGS_DIR!;!PYTHONPATH!"
    echo [通过] 已从 _pkgs 本地依赖目录加载 FastAPI
) else (
    python -c "import fastapi, uvicorn; print('fastapi', fastapi.__version__, '| uvicorn', uvicorn.__version__)" >nul 2>&1
    if %errorlevel% neq 0 (
        echo [提示] 检测到缺少 FastAPI 或 Uvicorn，正在安装到本地 _pkgs 目录...
        pip install --target="!PKGS_DIR!" --no-cache-dir fastapi uvicorn pydantic
        if %errorlevel% neq 0 (
            echo [提示] 本地目录安装失败，尝试全局安装...
            pip install --user fastapi uvicorn pydantic
        )
        if %errorlevel% neq 0 (
            echo [错误] 依赖安装失败，请手动执行：pip install fastapi uvicorn pydantic
            pause
            exit /b 1
        )
        echo [完成] 依赖安装成功
    ) else (
        echo [通过] FastAPI + Uvicorn 已就绪
    )
)
echo.

echo [步骤4] 检查向量库文件...
if not exist "!ROOT!\faiss_store\doctor_index\index.faiss" (
    echo [警告] 未找到医师向量库：faiss_store\doctor_index\index.faiss
    echo        请先运行构建脚本，否则服务会在启动阶段报错
) else if not exist "!ROOT!\faiss_store\public_index\index.faiss" (
    echo [警告] 未找到养生向量库：faiss_store\public_index\index.faiss
) else (
    echo [通过] 向量库文件已就位
)
echo.

echo ================================================
echo   即将启动 API 服务，监听地址：
echo     http://0.0.0.0:8000
echo     http://127.0.0.1:8000
echo   接口文档：
echo     http://127.0.0.1:8000/docs     (Swagger UI)
echo     http://127.0.0.1:8000/redoc    (ReDoc)
echo ================================================
echo.
echo 提示：关闭本窗口即停止服务。按 Ctrl+C 可优雅停止。
echo.

python "!ROOT!\main_api.py"

REM 脚本退出时给出提示（正常 Ctrl+C 也会走到这里）
echo.
echo ================================================
echo  API 服务已停止
echo ================================================
pause
exit /b 0
