@echo off
chcp 936 >nul 2>&1
setlocal enabledelayedexpansion

title 中医养生智能助手 - PyInstaller 打包脚本

echo ================================================================
echo            中医养生智能助手 - 一键打包脚本
echo ================================================================
echo.

REM ===== 步骤1：环境检查 =====
echo [步骤1] 环境检查...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python 环境
    pause
    exit /b 1
)
echo [正常] Python 已安装

REM ===== 步骤2：清理缓存 =====
echo.
echo [步骤2] 清理缓存与临时文件...
if exist build rmdir /s /q build 2>nul
if exist dist rmdir /s /q dist 2>nul
if exist __pycache__ rmdir /s /q __pycache__ 2>nul
if exist src\__pycache__ rmdir /s /q src\__pycache__ 2>nul
del /q *.pyc 2>nul
del /q src\*.pyc 2>nul
echo [完成] 缓存清理完毕

REM ===== 步骤3：执行打包 =====
echo.
echo [步骤3] 开始打包（入口：launcher.py，修复闪退）...
python -m PyInstaller tcm.spec --noconfirm
if errorlevel 1 (
    echo.
    echo [错误] 打包失败
    pause
    exit /b 1
)

REM ===== 步骤4：汇总结果 =====
echo.
echo ================================================================
echo                       打包完成
echo ================================================================
echo.
if exist "dist\中医养生智能助手\中医养生智能助手.exe" (
    echo [成功] exe 已生成
    echo   路径：dist\中医养生智能助手\中医养生智能助手.exe
    echo.
    for /f "tokens=*" %%s in ('powershell -command "(Get-ChildItem 'dist\中医养生智能助手' -Recurse ^| Measure-Object Length -Sum).Sum / 1MB"') do set "PKG_SIZE=%%s"
    echo   体积：约 !PKG_SIZE! MB
) else (
    echo [警告] exe 未找到
)
echo.
echo ================================================================
pause