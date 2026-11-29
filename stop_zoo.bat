@echo off
chcp 65001 >nul
echo 停止巡逻终端...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match 'zoo_ui_server|zoo_supervisor|zoo_ai.bridge' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo 已停止。
timeout /t 2 >nul
