#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/build/rose_engine}"
mkdir -p "$(dirname "$OUT")"
SRCS=("$ROOT"/c/src/*.c)
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror \
    -finput-charset=UTF-8 -fexec-charset=UTF-8 \
    -I"$ROOT/c/include" \
    "${SRCS[@]}" "$ROOT/c/cli/rose_engine_main.c" \
    -o "$OUT" -lm
echo "Built: $OUT"
