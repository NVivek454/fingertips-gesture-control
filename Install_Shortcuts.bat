@echo off
setlocal
set "APP_DIR=%~dp0"
set "EXE_PATH=%APP_DIR%dist\FingerTips.exe"
set "ICO_PATH=%APP_DIR%fingertips.ico"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$desktop = [Environment]::GetFolderPath('Desktop'); " ^
  "$programs = [Environment]::GetFolderPath('Programs'); " ^
  "foreach ($dir in @('%APP_DIR%', $desktop, $programs)) { " ^
  "  $sc = $ws.CreateShortcut((Join-Path $dir 'FingerTips.lnk')); " ^
  "  $sc.TargetPath = '%EXE_PATH%'; " ^
  "  $sc.WorkingDirectory = '%APP_DIR%'; " ^
  "  $sc.IconLocation = '%ICO_PATH%'; " ^
  "  $sc.Hotkey = 'Ctrl+Alt+F'; " ^
  "  $sc.Description = 'Launch FingerTips Hand Gesture Control (Ctrl+Alt+F)'; " ^
  "  $sc.Save(); " ^
  "}"
echo FingerTips shortcuts installed to Desktop and Start Menu (Shortcut key: Ctrl+Alt+F).
pause
