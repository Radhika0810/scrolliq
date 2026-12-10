@echo off
title ScrollIQ
color 0B
call venv\Scripts\activate
echo.
echo  ScrollIQ is starting...
echo  Open your browser and go to:  http://localhost:5000
echo  Press Ctrl+C to stop.
echo.
python app.py
pause
