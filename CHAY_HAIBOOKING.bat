@echo off
chcp 65001 >nul
cd /d "%~dp0"
title HAIBOOKING - Khach San va Tro Ly AI
if exist "C:\Users\HO MINH HAI\AppData\Local\Programs\Python\Python312\python.exe" (
    "C:\Users\HO MINH HAI\AppData\Local\Programs\Python\Python312\python.exe" start_haibooking.py
) else (
    python start_haibooking.py
)
pause
