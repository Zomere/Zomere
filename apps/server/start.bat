@echo off
chcp 65001 > NUL
setlocal

echo ========================================
echo   栖光镇 · 后端服务 一键启动
echo ========================================
echo.

cd /d "%~dp0"

set PYLIBS=%~dp0..\..\..\.pylibs
if exist "%PYLIBS%" (
    set PYTHONPATH=%PYLIBS%;.
) else (
    set PYTHONPATH=.
)

if not exist ".env" (
    echo [!] 未找到 .env，请先复制 .env.example 为 .env 并填写数据库密码
    pause
    exit /b 1
)

echo [1/2] 检查数据库与表结构...
python -m app.init_db
if errorlevel 1 (
    echo [X] 建库失败，请检查 .env 里的数据库配置
    pause
    exit /b 1
)

echo.
echo [2/2] 启动服务 http://127.0.0.1:8000  （接口文档 /docs）
echo     按 Ctrl+C 停止
echo.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

pause