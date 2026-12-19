@echo off
REM Lance ClipMaster (Windows). Installe les dependances au premier lancement.
cd /d "%~dp0"
if not exist .venv ( py -m venv .venv )
call .venv\Scripts\activate
pip install -q -r requirements.txt
python app.py
pause
