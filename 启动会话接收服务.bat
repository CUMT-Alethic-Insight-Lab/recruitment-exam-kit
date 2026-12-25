@echo off
rem 会话接收服务窗口（考场局域网交卷分流）：双击启动后保持窗口开着，关窗即停。
rem 考试机 config.json 里 upload_mode 改为 "lan"、lan_receiver_base 填本机局域网地址。
setlocal EnableExtensions DisableDelayedExpansion
title Alethic Insight 机试会话接收服务
cd /d "%~dp0"
set "PYEXE="
set "PYARGS="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -B -c "import sys,sqlite3,ssl,http.server;print(sys.version.split()[0],sys.executable);sys.exit(0 if (3,12)<=sys.version_info[:2]<(4,0) else 1)" >nul 2>nul && set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
for /f "delims=" %%P in ('where $PATH:python.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined PYEXE "%%P" -B -c "import sys,sqlite3,ssl,http.server;print(sys.version.split()[0],sys.executable);sys.exit(0 if (3,12)<=sys.version_info[:2]<(4,0) else 1)" >nul 2>nul && set "PYEXE=%%P"
)
for /f "delims=" %%P in ('where $PATH:py.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined PYEXE "%%P" -3.12 -B -c "import sys,sqlite3,ssl,http.server;print(sys.version.split()[0],sys.executable);sys.exit(0 if (3,12)<=sys.version_info[:2]<(4,0) else 1)" >nul 2>nul && (set "PYEXE=%%P" & set "PYARGS=-3.12")
)
if not defined PYEXE (
    echo [失败] 未找到可运行的 Python 3.12 或更新的 Python 3，请联系组织者修复安装。
    pause
    exit /b 1
)
echo 正在启动会话接收服务，请保持本窗口开着（考场期间勿关闭）。
echo 接收列表页：http://localhost:8897/  （考试机 config.json 的 lan_receiver_base 填本机局域网 IP:8897）
echo.
"%PYEXE%" %PYARGS% "%~dp0session_receiver.py" --port 8897
echo.
echo 会话接收服务已停止。如非有意关闭，请重新双击启动并检查组织者。
pause >nul
