@echo off
chcp 936 >nul 2>&1
setlocal enabledelayedexpansion

title 项目初始化 - 目录创建工具

set "DIRS[1]=data\processed"
set "DIRS[2]=vector_backup"
set "DIRS[3]=logs\token_log"
set "DIRS[4]=logs\error_log"
set "DIRS[5]=cache"
set "DIRS[6]=db"
set /a DIR_COUNT=6
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "ERR_LOG=!ROOT!\logs\error_log\init_error.log"

echo ================================================
echo            项目初始化 - 目录创建工具
echo ================================================
echo.
echo 项目根目录：%ROOT%
echo.

echo 【步骤1】检测Python环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo [错误] 未检测到Python环境！
    echo 请先安装Python 3.8+ 并添加到系统PATH。
    echo 下载地址：https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)
for /f "tokens=*" %%v in ('python --version 2^>^&1') do set "PY_VER=%%v"
echo [正常] Python环境检测通过：%PY_VER%
echo.

echo 【步骤2】可创建目录列表：
echo ------------------------------------------------
for /l %%i in (1,1,!DIR_COUNT!) do (
    set "dirpath=!DIRS[%%i]!"
    if exist "!ROOT!\!dirpath!\*" (
        echo   %%i. !dirpath!  [已存在]
    ) else (
        echo   %%i. !dirpath!  [待创建]
    )
)
echo ------------------------------------------------
echo   0. 一键全建
echo   q. 退出
echo ------------------------------------------------
echo.

set "USER_INPUT="
set /p "USER_INPUT=请输入序号，多个用空格分隔，或输入0全建："

if not defined USER_INPUT goto :no_input
goto :process_input

:no_input
echo.
echo [提示] 未输入任何内容，按默认执行一键全建。
set "USER_INPUT=0"

:process_input
echo.
echo ================================================
echo                开始处理目录创建
echo ================================================
echo.

set "CREATE_COUNT=0"
set "SKIP_COUNT=0"
set "FAIL_COUNT=0"

for %%i in (!USER_INPUT!) do (
    if "%%i"=="0" (
        for /l %%j in (1,1,!DIR_COUNT!) do (
            call :create_dir "!DIRS[%%j]!"
        )
        goto :summary
    ) else if "%%i"=="q" (
        echo 用户选择退出。
        goto :end
    ) else (
        set "valid=0"
        for /l %%n in (1,1,!DIR_COUNT!) do (
            if "%%i"=="%%n" set "valid=1"
        )
        if "!valid!"=="1" (
            call :create_dir "!DIRS[%%i]!"
        ) else (
            echo [跳过] 无效序号：%%i
        )
    )
)

:summary
echo.
echo ================================================
echo                处理结果汇总
echo ================================================
echo   新建目录数：!CREATE_COUNT!
echo   跳过已存在：!SKIP_COUNT!
echo   创建失败数：!FAIL_COUNT!
echo ================================================
echo.

if !FAIL_COUNT! gtr 0 (
    echo [警告] 有 !FAIL_COUNT! 个目录创建失败，详情见：!ERR_LOG!
) else (
    echo [完成] 全部目录处理完毕。
)

:end
echo.
echo 按任意键关闭窗口...
pause >nul
exit /b 0

:create_dir
set "target=%~1"
set "fullpath=!ROOT!\!target!"
if exist "!fullpath!\*" (
    echo   [跳过] !target! - 目录已存在
    set /a SKIP_COUNT+=1
) else (
    mkdir "!fullpath!" 2>nul
    if exist "!fullpath!\*" (
        echo   [新建] !target! - 创建成功
        set /a CREATE_COUNT+=1
    ) else (
        echo   [失败] !target! - 创建失败
        set /a FAIL_COUNT+=1
        call :write_error_log "!target!"
    )
)
goto :eof

:write_error_log
set "fail_dir=%~1"
set "log_dir=!ROOT!\logs\error_log"
if not exist "!log_dir!\*" mkdir "!log_dir!" 2>nul
set "ts=%date% %time%"
>>"!ERR_LOG!" echo [!ts!] 目录创建失败：!fail_dir! - 路径被占用或权限不足
goto :eof
