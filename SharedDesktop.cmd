@echo off
cd /d "%~dp0"
python shared_desktop.py
if errorlevel 1 pause
