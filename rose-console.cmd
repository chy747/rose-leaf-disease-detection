@echo off
rem Visual console for the rose leaf disease detection system (offline local web UI).
rem Usage: rose-console [--host 127.0.0.1] [--port 8765] [--no-browser]
python -m rose_detect console %*
