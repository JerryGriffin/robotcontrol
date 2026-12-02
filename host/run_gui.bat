@echo off
rem ============================================================================
rem  Langya Vision - PC upper GUI (SPAA layout) launcher
rem  Double-click to open the desktop HUD/preview window.
rem  Finds: python (venv first), ffmpeg (host\bin), then starts host\spaa_host.py
rem ============================================================================
setlocal
cd /d "%~dp0.."

set "PY=C:\Users\11603\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if exist "%~dp0bin\ffmpeg.exe" set "PATH=%~dp0bin;%PATH%"

echo [gui] python = %PY%
echo [gui] ffmpeg = %~dp0bin\ffmpeg.exe
"%PY%" host\spaa_host.py %*
if errorlevel 1 pause
