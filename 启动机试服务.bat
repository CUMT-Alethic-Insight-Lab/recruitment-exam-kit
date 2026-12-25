@echo off
rem 机试服务窗口（由「启动考试系统.bat」启动）。窗口常驻：关闭本窗口即停止服务；
rem 出错时打印报错并停在提示符（不闪退）。纯 cmd，禁 chcp，命令 token 全 ASCII。
setlocal EnableExtensions DisableDelayedExpansion
title Alethic Insight 招新机试服务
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
echo 启动考试系统服务，请保持本窗口开着；考试结束时关闭本窗口即停止服务。
echo.
"%PYEXE%" %PYARGS% "%~dp0exam_server.py"
echo.
echo 【考试系统已停止】按任意键关闭本窗口。
pause >nul
