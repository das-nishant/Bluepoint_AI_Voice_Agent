@echo off
cd /d "%~dp0\.."
python -m uvicorn bluepoint.api.app:app --app-dir backend\src --host 127.0.0.1 --port 8000
