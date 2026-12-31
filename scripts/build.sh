#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/build/rose_engine}"
# 构建前环境门禁：缺 gcc / cmake / make 时阻止编译，并打印可复制的安装命令。
PY="${PYTHON:-}"
if [ -z "$PY" ]; then PY="$(command -v python3 || true)"; fi
if [ -z "$PY" ]; then PY="$(command -v python || true)"; fi
if [ -n "$PY" ]; then
    set +e
    (cd "$ROOT" && "$PY" -B -m rose_detect preflight --profile build)
    PREFLIGHT_RC=$?
    set -e
    if [ "$PREFLIGHT_RC" -ne 0 ]; then
        echo "[build] 已阻止源码构建：请先按上面的安装命令补齐缺失工具链（确认环境后可设置 ROSE_SKIP_PREFLIGHT=1 跳过）。" >&2
        exit "$PREFLIGHT_RC"
    fi
fi
mkdir -p "$(dirname "$OUT")"
SRCS=("$ROOT"/c/src/*.c)
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror \
    -finput-charset=UTF-8 -fexec-charset=UTF-8 \
    -I"$ROOT/c/include" \
    "${SRCS[@]}" "$ROOT/c/cli/rose_engine_main.c" \
    -o "$OUT" -lm
echo "Built: $OUT"
