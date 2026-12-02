@echo off
REM ==========================================================
REM  Radiografia Energetica del Hogar - doble clic para abrir
REM ==========================================================
setlocal
cd /d "%~dp0"
title Radiografia Energetica del Hogar

if exist ".venv\Scripts\python.exe" goto instalar

echo [1/3] Primera vez: creando el entorno de Python...
where py >nul 2>nul
if %errorlevel%==0 (
    py -m venv .venv
) else (
    python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo  No se encontro Python. Instalelo desde https://www.python.org/downloads/
    echo  y marque la casilla "Add python.exe to PATH". Luego vuelva a abrir este archivo.
    pause
    exit /b 1
)

:instalar
if exist ".venv\instalado.ok" goto abrir
echo [2/3] Instalando librerias (solo la primera vez, unos minutos)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -e .
if errorlevel 1 goto error
echo ok> ".venv\instalado.ok"

:abrir
echo [3/3] Abriendo la aplicacion en el navegador...
echo  (No cierre esta ventana mientras usa la aplicacion. Para salir, cierrela.)
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8501"
".venv\Scripts\python.exe" -m streamlit run app\dashboard.py
goto fin

:error
echo.
echo  Hubo un error instalando las librerias. Revise su conexion a internet
echo  y vuelva a intentarlo. Si persiste, copie el mensaje de arriba.
pause
exit /b 1

:fin
endlocal
