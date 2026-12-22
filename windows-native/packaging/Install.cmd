@echo off
"%~dp0CodexStatus.Hook\CodexStatus.Hook.exe" --install
if errorlevel 1 (
  pause
  exit /b 1
)
start "" "%~dp0CodexStatus.Tray\CodexStatus.Tray.exe"
