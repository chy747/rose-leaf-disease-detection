param(
    [switch]$Sanitize,
    [string]$Out = "build\rose_engine.exe"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
# 构建前环境门禁：缺 gcc / cmake / make 时阻止编译，并打印可复制的安装命令。
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    Push-Location $root
    try {
        & $py.Source -B -m rose_detect preflight --profile build | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[build] 已阻止源码构建：请先按上面的安装命令补齐缺失工具链（确认环境后可设置 ROSE_SKIP_PREFLIGHT=1 跳过）。"
            exit $LASTEXITCODE
        }
    } finally {
        Pop-Location
    }
}
$include = Join-Path $root "c\include"
$outPath = Join-Path $root $Out
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $outPath) | Out-Null
$srcs = Get-ChildItem (Join-Path $root "c\src\*.c") | ForEach-Object { $_.FullName }
$main = Join-Path $root "c\cli\rose_engine_main.c"
$gccArgs = @(
    "-std=c11", "-O2",
    "-Wall", "-Wextra", "-Wpedantic", "-Wvla", "-Werror",
    "-D__USE_MINGW_ANSI_STDIO=1",
    "-finput-charset=UTF-8", "-fexec-charset=UTF-8",
    "-I$include",
    "-o", $outPath
)
if ($Sanitize) {
    $gccArgs += @("-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-g")
}
$gccArgs += $srcs
$gccArgs += $main
Write-Host "gcc $($gccArgs -join ' ')"
& gcc @gccArgs
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
Write-Host "Built: $outPath"
