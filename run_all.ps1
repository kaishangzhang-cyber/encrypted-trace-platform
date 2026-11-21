# run_all.ps1 — 一键复现核心链路：编译 -> 采集正式数据集 -> 特征分析出图
# 用法（项目根目录）： powershell -ExecutionPolicy Bypass -File run_all.ps1 [每站点次数]
#   默认每站点 20 次，共 5 站点；次数参数透传给 scripts/collect_dataset.py
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

# 1. 定位 MinGW gcc
$candidates = @(
  "C:\Program Files\mingw64\bin\gcc.exe",
  "C:\msys64\mingw64\bin\gcc.exe",
  "C:\msys64\ucrt64\bin\gcc.exe"
)
$gcc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $gcc) { $gcc = (Get-Command gcc -ErrorAction SilentlyContinue).Source }
if (-not $gcc) { Write-Error "未找到 gcc，请安装 MinGW-w64"; exit 1 }
$env:PATH = (Split-Path $gcc) + ";" + $env:PATH
Write-Host "using gcc: $gcc"

$flags = @("-std=c11","-Wall","-Wextra","-Werror","-D__USE_MINGW_ANSI_STDIO=1")
& gcc $flags src/trace_io.c src/trace_logger.c src/trace_server.c -o trace_server.exe -lws2_32
if ($LASTEXITCODE -ne 0) { Write-Error "server build failed"; exit 1 }
& gcc $flags src/trace_io.c src/trace_logger.c src/test_client.c -o test_client.exe -lws2_32
if ($LASTEXITCODE -ne 0) { Write-Error "client build failed"; exit 1 }
& gcc $flags src/trace_io.c src/trace_logger.c src/traffic_gen.c -o traffic_gen.exe -lws2_32
if ($LASTEXITCODE -ne 0) { Write-Error "traffic_gen build failed"; exit 1 }
Write-Host "build OK"

# 2. 采集正式数据集（5 站点 × N 次）
$runs = if ($args.Count -ge 1) { $args[0] } else { 20 }
$runRoot = Join-Path $root ("captures/run-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$datasetPath = Join-Path $runRoot "dataset"
python scripts/collect_dataset.py $runs $datasetPath
if ($LASTEXITCODE -ne 0) { Write-Error "dataset collection failed"; exit 1 }

# 3. 特征统计与对比图（读取 dataset/，产物落 charts/ 与汇总 CSV）
Push-Location $runRoot
try {
    python (Join-Path $root 'analyze.py') $datasetPath
    if ($LASTEXITCODE -ne 0) { Write-Error "analysis failed"; exit 1 }
} finally {
    Pop-Location
}

Write-Host "`n=== done ==="
Write-Host "output  : $runRoot"
Write-Host "charts  : charts/01..04 *.png"
Write-Host "tables  : feature_summary.csv, connection_summary.csv"
