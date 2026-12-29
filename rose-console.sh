#!/usr/bin/env bash
# Visual console for the rose leaf disease detection system (offline local web UI).
# Usage: ./rose-console.sh [--host 127.0.0.1] [--port 8765] [--no-browser]
exec python3 -m rose_detect console "$@"
