#!/usr/bin/env bash
# Unified CLI wrapper for the rose leaf disease detection system.
# Usage: ./rose-detect.sh <subcommand> [args...]  (equivalent to: python3 -m rose_detect ...)
exec python3 -m rose_detect "$@"
