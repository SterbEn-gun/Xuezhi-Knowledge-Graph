#Requires -Version 5.1
<#
  起本地后端（热重载）。

  用法：powershell -ExecutionPolicy Bypass -File scripts\dev-api.ps1
        可选：-Port 8080
#>
param(
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "apps\api"
$venvPy = Join-Path $api ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPy)) {
    throw "没找到虚拟环境，先跑 scripts\setup.ps1"
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Host "根目录没有 .env，会用 config.py 里的默认值（连 127.0.0.1 的 PG/Redis）" -ForegroundColor Yellow
}

Write-Host "API 启动中：http://127.0.0.1:$Port/docs" -ForegroundColor Green
Push-Location $api
try {
    & $venvPy -m uvicorn app.main:app --reload --port $Port
} finally {
    Pop-Location
}
