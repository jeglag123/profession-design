param(
    [int]$Port = 8000,
    [string]$Host_ = "127.0.0.1"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

Write-Host "LitMerge 服务启动中：http://$Host_`:$Port" -ForegroundColor Cyan
python -m uvicorn web.app:app --host $Host_ --port $Port
