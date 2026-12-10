@echo off
title ScrollIQ - Setup
color 0A
echo.
echo  ScrollIQ - one time setup
echo  --------------------------
python --version >nul 2>&1
if errorlevel 1 (
    echo  Python was not found. Install Python from python.org and tick "Add Python to PATH".
    pause
    exit /b 1
)
echo  [1/3] Creating virtual environment...
python -m venv venv
echo  [2/3] Upgrading pip...
call venv\Scripts\activate
python -m pip install --upgrade pip --quiet
echo  [3/3] Installing packages...
pip install -r requirements.txt
echo.
echo  Setup finished. Now double-click START.bat
pause
