# build.ps1 — 一键编译 D1 联调程序（含 TraceLogger）
# 用法：在本目录下执行  powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

# 自动定位本机 MinGW gcc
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

Set-Location $root
$flags = @("-std=c11","-Wall","-Wextra","-Werror","-D__USE_MINGW_ANSI_STDIO=1")

& gcc $flags src/trace_io.c src/trace_logger.c src/trace_server.c -o trace_server.exe -lws2_32
if ($LASTEXITCODE -ne 0) { Write-Error "server build failed"; exit 1 }

& gcc $flags src/trace_io.c src/trace_logger.c src/test_client.c -o test_client.exe -lws2_32
if ($LASTEXITCODE -ne 0) { Write-Error "client build failed"; exit 1 }

Write-Host "build OK -> trace_server.exe, test_client.exe"
Write-Host "run: .\trace_server.exe --once  (terminal 1)"
Write-Host "     .\test_client.exe          (terminal 2)"

& gcc $flags src/trace_io.c src/trace_logger.c src/traffic_gen.c -o traffic_gen.exe -lws2_32
if ($LASTEXITCODE -ne 0) { throw 'traffic_gen build failed' }
