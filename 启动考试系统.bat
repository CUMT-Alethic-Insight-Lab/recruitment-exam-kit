@echo off
rem Alethic Insight exam kit launcher (pure cmd, no PowerShell).
rem IMPORTANT: keep this file ANSI/GBK encoded; keep command tokens ASCII; never add chcp.
setlocal EnableExtensions DisableDelayedExpansion
title Alethic Insight 社团招新机试
cd /d "%~dp0"

set "CONFIG=%~dp0config.json"
if not exist "%CONFIG%" (
    echo.
    echo [失败] 缺少 config.json。请保留作答数据，联系组织者恢复原配置。
    echo.
    pause
    exit /b 1
)

rem ---------- 1. locate python ----------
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

set "GITDIR="
for %%G in ("%LOCALAPPDATA%\Programs\AlethicTools\git\cmd\git.exe") do (
    if exist "%%~G"  "%PYEXE%" %PYARGS% -B -c "import re,subprocess,sys;p=subprocess.run([sys.argv[1],*['--version']],capture_output=True,text=True,timeout=15);sys.exit(0 if p.returncode==0 and re.fullmatch(r'git version 2\.\d+\.\d+(?:\.[A-Za-z0-9.]+)?',(p.stdout+p.stderr).strip()) else 1)" "%%~G" >nul 2>nul && set "GITDIR=%%~dpG"
)
for /f "delims=" %%G in ('where $PATH:git.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined GITDIR  "%PYEXE%" %PYARGS% -B -c "import re,subprocess,sys;p=subprocess.run([sys.argv[1],*['--version']],capture_output=True,text=True,timeout=15);sys.exit(0 if p.returncode==0 and re.fullmatch(r'git version 2\.\d+\.\d+(?:\.[A-Za-z0-9.]+)?',(p.stdout+p.stderr).strip()) else 1)" "%%G" >nul 2>nul && set "GITDIR=%%~dpG"
)
if defined GITDIR (
    set "PATH=%GITDIR%;%PATH%"
) else (
    echo [提示] 未找到可运行的 Git 2.x，请联系组织者修复安装。
)
rem ---------- 2. make sure AlethicTools resolve even if user PATH is not refreshed yet ----------
if exist "%LOCALAPPDATA%\Programs\AlethicTools" set "PATH=%LOCALAPPDATA%\Programs\AlethicTools\opencode;%LOCALAPPDATA%\Programs\AlethicTools\node;%LOCALAPPDATA%\Programs\AlethicTools\kimi\node_modules\.bin;%PATH%"

rem ---------- 3. read config via python into a temp mbcs env bat, then call it ----------
set "AGENT=kimi"
set "WEBCMD=kimi web"
set "WORKDIR=%~dp0"
set "PORT=8899"
set "ENVBAT=%TEMP%\exam_env_%RANDOM%.bat"
"%PYEXE%" %PYARGS% -c "import json,os;c=json.load(open(os.environ['CONFIG'],encoding='utf-8'));a=c.get('agent','kimi');a=a if a in ('kimi','opencode') else 'kimi';w=c.get(a+'_web_cmd') or (a+' web');d=c.get('agent_workdir') or '';p=str(int(c.get('exam_port',8899)));q=chr(34);L=['set '+q+'AGENT='+a+q,'set '+q+'WEBCMD='+w+q,'set '+q+'WORKDIR='+d+q,'set '+q+'PORT='+p+q];open(os.environ['ENVBAT'],'w',encoding='mbcs',errors='replace').write(chr(10).join(L))"
if errorlevel 1 (
    echo [失败] 无法读取配置或写入临时文件，请联系组织者。
    pause
    exit /b 1
)
call "%ENVBAT%"
del "%ENVBAT%" >nul 2>nul
if not defined WORKDIR set "WORKDIR=%~dp0"
if not exist "%WORKDIR%\." (
    echo [失败] 原工作目录不存在，请恢复原目录并联系组织者，不要在其他目录继续作答。
    pause
    exit /b 1
)

rem ---------- 4. start exam server (opens browser automatically) ----------
echo 正在启动考试系统，请稍候…
start "机试服务" "%~dp0启动机试服务.bat"

set /a TRIES=0
:waitloop
"%PYEXE%" %PYARGS% -c "import socket,sys;s=socket.socket();s.settimeout(0.5);sys.exit(0 if s.connect_ex(('127.0.0.1',%PORT%))==0 else 1)" >nul 2>nul
if not errorlevel 1 goto server_ready
set /a TRIES+=1
if %TRIES% geq 20 goto server_fail
ping -n 2 127.0.0.1 >nul
goto waitloop

:server_fail
echo.
echo [提示] 考试系统 20 秒内没有启动成功。请查看弹出的「机试服务」窗口里的报错信息；
echo        若看不懂，请截图联系组织者。AI 作答工具窗口仍会照常尝试打开。
echo.

:server_ready
if %TRIES% lss 20 echo 考试系统已启动，浏览器将自动打开机试页面（http://127.0.0.1:%PORT%）。

rem ---------- 5. launch AI tool web UI in workdir (new window) ----------
set "WEBCMD_EXE="
for /f "tokens=1" %%W in ("%WEBCMD%") do set "WEBCMD_EXE=%%W"
where %WEBCMD_EXE% >nul 2>nul
if errorlevel 1 (
    echo.
    echo [提示] 没有找到 "%WEBCMD_EXE%" 命令，AI 作答工具可能没有安装成功。
    echo        机试页面不受影响；需要作答时请联系组织者。
    echo.
    goto done
)
start "%AGENT% 作答工具" /D "%WORKDIR%" cmd /k "%WEBCMD%"

:done
echo.
echo 启动完成。本窗口可以关闭（请保留「机试服务」窗口）。
ping -n 9 127.0.0.1 >nul
exit /b 0
