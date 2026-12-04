@echo off
rem Abre el traductor con doble clic. La primera vez instala lo necesario.
cd /d "%~dp0"
python -c "import customtkinter, faster_whisper, deep_translator" 2>nul
if errorlevel 1 (
  echo Instalando lo necesario, espera un momento...
  python -m pip install -r requirements.txt
)
start "" pythonw interfaz.py
