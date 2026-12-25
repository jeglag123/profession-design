@echo off
chcp 65001 >nul
cd /d "%~dp0"
title LitMerge 一键启动
echo [1/2] 检查并安装依赖...
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo 依赖安装失败：请确认已安装 Python 3.12 并已加入 PATH。
  pause
  exit /b 1
)
echo [2/2] 启动 LitMerge：http://127.0.0.1:8000
echo 关闭此窗口即可停止服务。
start "" http://127.0.0.1:8000
python -m uvicorn web.app:app --host 127.0.0.1 --port 8000
pause
