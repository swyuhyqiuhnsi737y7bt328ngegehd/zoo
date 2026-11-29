@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================
echo   守夜人 · 巡逻终端 一键启动
echo ==========================================

echo [1/5] 停止旧进程...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match 'zoo_ui_server|zoo_supervisor|zoo_ai.bridge' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 >nul

echo [2/5] 启动终端服务...
start "" /min cmd /c "python -X utf8 terminal\zoo_supervisor.py > terminal\server.log 2>&1"

echo [3/5] 等待 http://127.0.0.1:8899 ...
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { Invoke-WebRequest -Uri 'http://127.0.0.1:8899/' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 500 } }; exit 1"
if errorlevel 1 (
  echo    终端启动失败，日志：terminal\server.log
  timeout /t 10 >nul
  exit /b 1
)

if /I "%~1"=="--keep" (
  echo [4/5] 保留当前进度。
) else (
  echo [4/5] 初始化第一夜...
  python -X utf8 -m zoo_ai.bridge --ui terminal --reset
)

echo [5/5] 启动主持人桥...
start "" /min /d "%~dp0" cmd /c "python -X utf8 -m zoo_ai.bridge --ui terminal --watch > terminal\bridge.log 2>&1"
timeout /t 3 >nul

start "" http://127.0.0.1:8899/
echo.
echo 完成。若页面没反应：
echo   1) 刷新页面（Ctrl+F5）
echo   2) 看 terminal\server.log 与 terminal\bridge.log
echo 停止服务：stop_zoo.bat
timeout /t 6 >nul
endlocal
