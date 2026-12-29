@echo off
cd /d "%~dp0"
node gpt\server.mjs --open
if errorlevel 1 pause
