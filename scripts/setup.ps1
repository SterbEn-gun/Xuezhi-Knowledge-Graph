#Requires -Version 5.1
<#
  一次性初始化本地开发环境：
  - 建 apps/api/.venv（优先用 Python 3.12）
  - 装 requirements.txt
  - 根目录没有 .env 时从 .env.example 复制一份

  用法：powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
        可选：-Python "C:\path\to\python.exe"
#>
param(
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "apps\api"
$venv = Join-Path $api ".venv"
$venvPy = Join-Path $venv "Scripts\python.exe"

if (-not $Python) {
    # 1) py 启动器里的 3.12；2) uv 管的解释器；3) 系统 python
    $uvPy = Join-Path $env:APPDATA "uv\python\cpython-3.12.14-windows-x86_64-none\python.exe"
    foreach ($candidate in @($uvPy)) {
        if (Test-Path $candidate) { $Python = $candidate; break }
    }
    if (-not $Python -and (Get-Command py -ErrorAction SilentlyContinue)) {
        try { & py -3.12 -V *> $null; if ($LASTEXITCODE -eq 0) { $Python = "py -3.12" } } catch { }
    }
    if (-not $Python -and (Get-Command python -ErrorAction SilentlyContinue)) { $Python = "python" }
}
if (-not $Python) {
    throw "找不到 Python 3.11+。装一个，或用 -Python 指定解释器路径。"
}

Write-Host "使用解释器：$Python"

if (-not (Test-Path $venvPy)) {
    Write-Host "创建虚拟环境 $venv ..."
    if ($Python -like "py *") {
        & py -3.12 -m venv $venv
    } else {
        & $Python -m venv $venv
    }
    if (-not (Test-Path $venvPy)) { throw "虚拟环境创建失败，看看上面 Python 的输出。" }
} else {
    Write-Host "虚拟环境已存在，跳过创建"
}

Write-Host "升级 pip 并安装依赖（首次会慢几分钟）..."
& $venvPy -m pip install --upgrade pip --quiet
& $venvPy -m pip install -r (Join-Path $api "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "依赖安装失败" }

$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root ".env.example") $envFile
    Write-Host "已生成 .env —— 记得把 LLM_API_KEY 填成真的" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "完成。下一步：" -ForegroundColor Green
Write-Host "  1) 起 Redis（Memurai / Docker / WSL 任选）"
Write-Host "  2) scripts\dev-api.ps1"
Write-Host "  3) scripts\dev-worker.ps1"
