#Requires -Version 5.1
<#
  起本地 Celery worker。
  Windows 上 Celery 的 prefork 池起不来，所以固定 --pool=solo（同一时刻一个任务）。

  用法：powershell -ExecutionPolicy Bypass -File scripts\dev-worker.ps1
        可选：-Queues "default,parse"   只消费指定队列
#>
param(
    [string]$Queues = "default,parse,ai,report"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "apps\api"
$venvPy = Join-Path $api ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPy)) {
    throw "没找到虚拟环境，先跑 scripts\setup.ps1"
}

# 探一下 broker，省得 worker 起来刷一堆 ConnectionRefused 再退出
function Test-Port([string]$HostName, [int]$Port, [int]$TimeoutMs = 800) {
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $task = $client.ConnectAsync($HostName, $Port)
        $ok = $task.Wait($TimeoutMs)
        $client.Close()
        return $ok
    } catch {
        return $false
    }
}

if (-not (Test-Port "127.0.0.1" 6379)) {
    Write-Host "连不上 Redis（127.0.0.1:6379）。" -ForegroundColor Red
    Write-Host "先起一个：Memurai 服务 / docker compose up -d / WSL 里 redis-server" -ForegroundColor Yellow
    throw "broker 不可用"
}

Write-Host "Redis OK，启动 worker（队列：$Queues）..." -ForegroundColor Green
Push-Location $api
try {
    & $venvPy -m celery -A app.tasks.celery_app worker `
        --loglevel=info `
        --pool=solo `
        --queues=$Queues
} finally {
    Pop-Location
}
