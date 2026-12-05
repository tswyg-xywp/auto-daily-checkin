# 一键准备 Windows 环境（在 PowerShell 中运行）
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"

Write-Host "== 1/3 检查 Python ==" -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw "没找到 python。请先安装 Python 3.9+（安装时勾选 Add to PATH）" }
$ver = (& python -c "import sys;print('%d.%d'%sys.version_info[:2])").Trim()
Write-Host "Python $ver"
if ([version]$ver -lt [version]"3.9") { throw "需要 Python 3.9 及以上，当前 $ver" }

Write-Host "== 2/3 安装依赖 ==" -ForegroundColor Cyan
& python -m pip install --upgrade pip | Out-Null
& python -m pip install --upgrade Pillow
Write-Host "可选：安装 uiautomation 以启用元素树（不装也能用，退回纯像素点击）"
& python -m pip install --upgrade uiautomation

Write-Host "== 3/3 自检 ==" -ForegroundColor Cyan
& python -c "import PIL; print('Pillow', PIL.__version__)"
Push-Location $PSScriptRoot
try {
    & python .\cua_driver_win.py list_windows | Select-Object -First 1
    Write-Host "`n如果上面输出了窗口列表，说明权限与截图都正常。" -ForegroundColor Green
    Write-Host "注意：Windows 没有 TCC 授权弹窗，但目标 App 若以管理员运行，脚本也必须管理员运行。" -ForegroundColor Yellow
} finally {
    Pop-Location
}
