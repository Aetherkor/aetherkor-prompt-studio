@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import PySide6" 1>nul 2>nul
if errorlevel 1 (
  echo Installation des composants graphiques, une seule fois...
  "%PY%" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo L'installation a echoue.
    pause
    exit /b 1
  )
)
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
"%PY%" -m suno_prompt
if errorlevel 1 (
  echo.
  echo Le programme s'est arrete.
  pause
)
