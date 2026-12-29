param(
    [switch]$Sanitize,
    [string]$Out = "build\rose_engine.exe"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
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
