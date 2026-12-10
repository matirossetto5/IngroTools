@echo off
cd /d "%~dp0"

rem Preferimos el lanzador oficial "py" (py.exe / pyw.exe) en vez de
rem confiar en que "pythonw" del PATH resuelva a la version correcta:
rem si hay mas de un Python instalado, el orden del PATH puede llevar
rem a una version sin las dependencias (matplotlib, PyMuPDF), y como
rem pythonw no muestra consola, la ventana no aparece y no se ve
rem ningun error -- por eso primero verificamos las dependencias con
rem una version "de consola" antes de lanzar la ventana.

set LANZADOR=
where py >nul 2>nul
if not errorlevel 1 set LANZADOR=py
if not defined LANZADOR (
    where python >nul 2>nul
    if not errorlevel 1 set LANZADOR=python
)
if not defined LANZADOR goto sin_python

if "%LANZADOR%"=="py" (
    py -3 -c "import PySide6, matplotlib, pymupdf" 2>nul
) else (
    python -c "import PySide6, matplotlib, pymupdf" 2>nul
)
if errorlevel 1 goto faltan_dependencias

if "%LANZADOR%"=="py" (
    start "" pyw -3 main.py
    goto fin
)

rem Respaldo sin el lanzador "py": derivamos pythonw.exe de la MISMA
rem carpeta que el "python" ya verificado arriba (en vez de buscar
rem "pythonw" de nuevo en el PATH), para no volver a correr el riesgo
rem de que python.exe y pythonw.exe resuelvan a instalaciones
rem distintas si hay mas de un Python instalado.
for /f "delims=" %%P in ('where python') do (
    set PYTHON_RUTA=%%P
    goto python_encontrado
)
:python_encontrado
for %%F in ("%PYTHON_RUTA%") do set PYTHON_CARPETA=%%~dpF

if exist "%PYTHON_CARPETA%pythonw.exe" (
    start "" "%PYTHON_CARPETA%pythonw.exe" main.py
    goto fin
)

python main.py
if errorlevel 1 goto error_inesperado
goto fin

:faltan_dependencias
chcp 65001 >nul
echo.
echo Falta instalar dependencias de Python (PySide6, matplotlib, numpy y/o PyMuPDF).
echo Abri una terminal en esta carpeta y ejecuta:
echo.
if "%LANZADOR%"=="py" (
    echo     py -3 -m pip install PySide6 matplotlib numpy pymupdf
) else (
    echo     python -m pip install PySide6 matplotlib numpy pymupdf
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
echo Hubo un error al iniciar la aplicacion (ver arriba).
echo.
pause

:fin
