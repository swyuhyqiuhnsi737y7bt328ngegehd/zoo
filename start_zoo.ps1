# SPDX-License-Identifier: Apache-2.0
# 守夜人 · 巡逻终端 一键启动（PowerShell 版，服务与窗口解耦）
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$keep = $args -contains "--keep"

Write-Host "[1/5] 停止旧进程..." -ForegroundColor Cyan
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq "python.exe" -and $_.CommandLine -match "zoo_ui_server|zoo_supervisor|zoo_ai.bridge" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Write-Host "[2/5] 启动终端服务..." -ForegroundColor Cyan
$serverOut = Join-Path $root "terminal\server.log"
$serverErr = Join-Path $root "terminal\server.err"
Start-Process -FilePath "python" `
  -ArgumentList "-X", "utf8", "terminal\zoo_supervisor.py" `
  -WorkingDirectory $root -WindowStyle Hidden `
  -RedirectStandardOutput $serverOut -RedirectStandardError $serverErr

Write-Host "[3/5] 等待 http://127.0.0.1:8899 ..." -ForegroundColor Cyan
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  $c = New-Object System.Net.Sockets.TcpClient
  try {
    $c.Connect("127.0.0.1", 8899)
    if ($c.Connected) { $ok = $true; $c.Close(); break }
  } catch { }
  finally { $c.Dispose() }
  Start-Sleep -Milliseconds 300
}
if (-not $ok) {
  Write-Host "    终端启动失败，看 terminal\server.err" -ForegroundColor Red
  Start-Sleep -Seconds 10
  exit 1
}

if ($keep) {
  Write-Host "[4/5] 保留当前进度。" -ForegroundColor Cyan
} else {
  Write-Host "[4/5] 初始化第一夜..." -ForegroundColor Cyan
  & python -X utf8 -m zoo_ai.bridge --ui terminal --reset
}

Write-Host "[5/5] 启动主持人桥..." -ForegroundColor Cyan
$bridgeOut = Join-Path $root "terminal\bridge.log"
$bridgeErr = Join-Path $root "terminal\bridge.err"
Start-Process -FilePath "python" `
  -ArgumentList "-X", "utf8", "-m", "zoo_ai.bridge", "--ui", "terminal", "--watch" `
  -WorkingDirectory $root -WindowStyle Hidden `
  -RedirectStandardOutput $bridgeOut -RedirectStandardError $bridgeErr

Start-Sleep -Seconds 2
Start-Process "http://127.0.0.1:8899/"
Write-Host ""
Write-Host "完成。服务已在后台独立运行，关闭本窗口不受影响。" -ForegroundColor Green
Write-Host "停止：stop_zoo.bat    日志：terminal\server.log / bridge.log" -ForegroundColor DarkGray
Start-Sleep -Seconds 3
