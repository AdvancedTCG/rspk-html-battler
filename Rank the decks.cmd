@echo off
cd /d "%~dp0"
title Deck ranking
wsl -d Ubuntu -- python3 rank.py
pause
