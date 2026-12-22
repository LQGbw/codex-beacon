@echo off
"%~dp0CodexStatus.Hook\CodexStatus.Hook.exe" --install-antigravity
if errorlevel 1 (
  pause
  exit /b 1
)
echo Antigravity monitoring enabled. Start or continue a conversation in Antigravity.
pause
