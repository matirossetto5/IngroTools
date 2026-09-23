@echo off
rem Doble clic para abrir la plataforma INGROMA (el tablero de herramientas).
rem Mismo patron que Ingrowind/Calcular_Edificio.bat: primero se verifican
rem las dependencias con una version "de consola" de Python (si el lanzador
rem sin consola fallara en silencio, no se veria ningun error), y recien
rem despues se abre la ventana sin consola de por medio.

cd /d "%~dp0shell"

set LANZADOR=
where py >nul 2>nul
if not errorlevel 1 set LANZADOR=py
if not defined LANZADOR (
    where python >nul 2>nul
    if not errorlevel 1 set LANZADOR=python
)
if not defined LANZADOR goto sin_python

if "%LANZADOR%"=="py" (
    py -3 -c "import PySide6" 2>nul
) else (
    python -c "import PySide6" 2>nul
)
if errorlevel 1 goto falta_pyside6

if "%LANZADOR%"=="py" (
    start "" pyw -3 main.py
    goto fin
)

rem Respaldo sin el lanzador "py": derivamos pythonw.exe probando cada
rem "python" que devuelva "where" (puede haber mas de uno en el PATH, por
rem ejemplo el stub de Microsoft Store primero, que no tiene pythonw.exe
rem al lado) hasta encontrar uno que sí lo tenga.
set PYTHONW_RUTA=
for /f "delims=" %%P in ('where python') do (
    if not defined PYTHONW_RUTA call :probar_pythonw "%%P"
)

if defined PYTHONW_RUTA (
    start "" "%PYTHONW_RUTA%" main.py
    goto fin
)

python main.py
if errorlevel 1 goto error_inesperado
goto fin

:probar_pythonw
for %%F in ("%~1") do set PYTHON_CARPETA=%%~dpF
if exist "%PYTHON_CARPETA%pythonw.exe" set PYTHONW_RUTA=%PYTHON_CARPETA%pythonw.exe
goto :eof

:falta_pyside6
chcp 65001 >nul
echo.
echo Falta instalar PySide6 (la interfaz grafica de la plataforma).
echo Abri una terminal en esta carpeta y ejecuta:
echo.
if "%LANZADOR%"=="py" (
    echo     py -3 -m pip install PySide6
) else (
    echo     python -m pip install PySide6
)
echo.
echo y despues volve a hacer doble clic en este archivo.
echo.
pause
goto fin

:sin_python
chcp 65001 >nul
echo.
echo No se encontro Python instalado. Instalalo desde
echo https://www.python.org/downloads/ y marca la casilla
echo "Add python.exe to PATH" durante la instalacion.
echo.
pause
goto fin

:error_inesperado
echo.
echo Hubo un error al iniciar la plataforma (ver arriba).
echo.
pause

:fin
