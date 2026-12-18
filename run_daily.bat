@echo off
cd /d "C:\Users\jeje oluwayankunmi\.gemini\antigravity\scratch\lead-finder"
if not exist logs mkdir logs
"C:\Users\jeje oluwayankunmi\AppData\Local\Microsoft\WinGet\Links\uv.exe" run python -m src.pipeline >> "logs\daily.log" 2>&1
