@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
echo Preparation de l'outil de construction...
"%PY%" -m pip install -r "%~dp0requirements.txt" pyinstaller
if errorlevel 1 (
  echo L'installation a echoue.
  pause
  exit /b 1
)
echo Construction de l'executable. Cela peut prendre quelques minutes...
"%PY%" -m PyInstaller --noconfirm --clean --windowed --name AetherkorPromptStudio --icon "assets\icone.ico" --paths "src" --add-data "data;data" --add-data "assets\icone.png;assets" --add-data "assets\icone.ico;assets" --hidden-import keyring.backends.Windows --collect-submodules keyring.backends demarrer.py
if errorlevel 1 (
  echo.
  echo La construction a echoue.
  pause
  exit /b 1
)
echo.
echo L'executable est pret :
echo %~dp0dist\AetherkorPromptStudio\AetherkorPromptStudio.exe
echo Double-cliquez dessus. Python n'est pas necessaire.
pause
