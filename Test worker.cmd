@echo off
cd /d "%~dp0"
title Test worker
wsl -d Ubuntu -- python3 worker.py
pause
