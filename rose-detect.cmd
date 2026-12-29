@echo off
rem Unified CLI wrapper for the rose leaf disease detection system.
rem Usage: rose-detect <subcommand> [args...]  (equivalent to: python -m rose_detect ...)
python -m rose_detect %*
