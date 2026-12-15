@echo off
chcp 65001 >nul
title AGENT-RAA: Shadows of AI
cd /d "%~dp0"

echo.
echo   AGENT-RAA: Shadows of AI
echo   -------------------------
echo.

python --version >nul 2>&1
if errorlevel 1 goto nopython

echo   جاري التأكد من المكتبات المطلوبة...
python -c "import panda3d.core, numpy, yaml, PIL.Image" >nul 2>&1
if errorlevel 1 (
    echo   تثبيت المكتبات لأول مرة، قد يأخذ بضع دقائق...
    python -m pip install -r requirements.txt
    if errorlevel 1 goto pipfail
)

echo   جاري تشغيل اللعبة...
python -X utf8 main.py %*
if errorlevel 1 goto crash

goto end

:nopython
echo   لم أجد Python على هذا الجهاز.
echo.
echo   حمّل Python من الموقع الرسمي: https://www.python.org/downloads/
echo   وأثناء التثبيت ضع علامة على الخيار: Add Python to PATH
echo   ثم شغّل هذا الملف مرة أخرى.
echo.
if "%~1"=="" pause
exit /b 1

:pipfail
echo.
echo   تعذّر تثبيت المكتبات. تأكد من اتصال الإنترنت ثم شغّل الملف مرة أخرى.
echo.
if "%~1"=="" pause
exit /b 1

:crash
echo.
echo   توقّف التشغيل. اقرأ الرسالة أعلاه، أو راجع ملف README.md.
echo.
if "%~1"=="" pause
exit /b 1

:end
exit /b 0
