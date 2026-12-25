# 生成 GBK 编码的 启动考试系统.bat（避免 UTF-8+chcp 65001 的 cmd 解析错位 bug）
# 命令 token 全 ASCII；中文仅出现在 title/echo 等展示性字符串；禁止 chcp。
# 读取 config 用 python 直接写 mbcs 编码临时 bat 再 call，WORKDIR 用 if not exist 兜底。
import json
import sys
from pathlib import Path

components = json.loads((Path(__file__).parent / "installer/components_spec.json").read_text("utf-8"))["components"]
python = components["python"]
git = components["git"]
probe = " ".join(python["probe_args"][:-1]) + ' "' + python["probe_args"][-1] + '"'
launcher = " ".join(python["launcher_args"])

PYTHON_PROBE = rf"""set "PYEXE="
set "PYARGS="
if exist "{python['verify_files'][0]}" (
    "{python['verify_files'][0]}" {probe} >nul 2>nul && set "PYEXE={python['verify_files'][0]}"
)
for /f "delims=" %%P in ('where $PATH:python.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined PYEXE "%%P" {probe} >nul 2>nul && set "PYEXE=%%P"
)
for /f "delims=" %%P in ('where $PATH:py.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined PYEXE "%%P" {launcher} {probe} >nul 2>nul && (set "PYEXE=%%P" & set "PYARGS={launcher}")
)
if not defined PYEXE (
    echo [失败] 未找到可运行的 Python 3.12 或更新的 Python 3，请联系组织者修复安装。
    pause
    exit /b 1
)"""

git_check = (
    ' "%PYEXE%" %PYARGS% -B -c "import re,subprocess,sys;'
    f"p=subprocess.run([sys.argv[1],*{git['probe_args']}],capture_output=True,text=True,timeout=15);"
    f"sys.exit(0 if p.returncode==0 and re.fullmatch(r'{git['version_regex']}',(p.stdout+p.stderr).strip()) else 1)\""
)
GIT_PROBE = rf"""set "GITDIR="
for %%G in ("{git['verify_files'][0]}") do (
    if exist "%%~G" {git_check} "%%~G" >nul 2>nul && set "GITDIR=%%~dpG"
)
for /f "delims=" %%G in ('where $PATH:git.exe 2^>nul ^| findstr /i /v /l /c:"\WindowsApps\\"') do (
    if not defined GITDIR {git_check} "%%G" >nul 2>nul && set "GITDIR=%%~dpG"
)
if defined GITDIR (
    set "PATH=%GITDIR%;%PATH%"
) else (
    echo [提示] 未找到可运行的 Git 2.x，请联系组织者修复安装。
)"""


BAT = rf'''@echo off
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
{PYTHON_PROBE}

{GIT_PROBE}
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
'''

WRAPPER = rf'''@echo off
rem 机试服务窗口（由「启动考试系统.bat」启动）。窗口常驻：关闭本窗口即停止服务；
rem 出错时打印报错并停在提示符（不闪退）。纯 cmd，禁 chcp，命令 token 全 ASCII。
setlocal EnableExtensions DisableDelayedExpansion
title Alethic Insight 招新机试服务
cd /d "%~dp0"
{PYTHON_PROBE}
echo 启动考试系统服务，请保持本窗口开着；考试结束时关闭本窗口即停止服务。
echo.
"%PYEXE%" %PYARGS% "%~dp0exam_server.py"
echo.
echo 【考试系统已停止】按任意键关闭本窗口。
pause >nul
'''

RECEIVER = rf'''@echo off
rem 会话接收服务窗口（考场局域网交卷分流）：双击启动后保持窗口开着，关窗即停。
rem 考试机 config.json 里 upload_mode 改为 "lan"、lan_receiver_base 填本机局域网地址。
setlocal EnableExtensions DisableDelayedExpansion
title Alethic Insight 机试会话接收服务
cd /d "%~dp0"
{PYTHON_PROBE}
echo 正在启动会话接收服务，请保持本窗口开着（考场期间勿关闭）。
echo 接收列表页：http://localhost:8897/  （考试机 config.json 的 lan_receiver_base 填本机局域网 IP:8897）
echo.
"%PYEXE%" %PYARGS% "%~dp0session_receiver.py" --port 8897
echo.
echo 会话接收服务已停止。如非有意关闭，请重新双击启动并检查组织者。
pause >nul
'''

if __name__ == "__main__":
    outputs = [("启动考试系统.bat", BAT), ("启动机试服务.bat", WRAPPER), ("启动会话接收服务.bat", RECEIVER)]
    for i, (name, body) in enumerate(outputs, 1):
        if len(sys.argv) > 1 and i >= len(sys.argv):
            continue
        out = sys.argv[i] if i < len(sys.argv) else name
        Path(out).write_bytes(body.replace("\n", "\r\n").encode("gbk"))
