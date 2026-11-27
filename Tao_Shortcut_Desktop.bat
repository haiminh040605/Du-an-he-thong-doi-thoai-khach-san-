@echo off
chcp 65001 >nul
title Tao Shortcut Haibooking ra Desktop

cd /d "%~dp0"

echo ======================================================================
echo    DANG TAO PHIM TAT (SHORTCUT) HAIBOOKING RA MAN HINH DESKTOP...
echo ======================================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create_shortcut.ps1"

echo.
pause
