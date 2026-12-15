@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Radar Usato - compilazione
echo ==================================================
echo  Radar Usato - compilazione dell'eseguibile
echo ==================================================
echo Cartella di lavoro: %cd%
echo.

rem --- 0) il progetto deve essere estratto, non aperto dentro lo zip
if not exist "launcher.py" goto notextracted
if not exist "web\index.html" goto notextracted

rem --- opzioni: -OneDir (cartella invece di un solo file), -Lite (senza Facebook/Playwright)
set "MODE=--onefile"
set "EXTRA=--collect-all playwright"
:args
if "%~1"=="" goto argsdone
if /i "%~1"=="-OneDir" set "MODE=--onedir"
if /i "%~1"=="-Lite" set "EXTRA=--exclude-module playwright"
shift
goto args
:argsdone

rem --- 1) trova un Python VERO (il "python" del Microsoft Store senza Python installato non conta)
set "PY="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto havepy
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto havepy
goto nopython
:havepy
%PY% -c "import sys,struct; sys.exit(0 if (struct.calcsize('P')==8 and sys.version_info[:2]>=(3,10)) else 1)"
if errorlevel 1 goto badpython
echo Python trovato:
%PY% --version
echo.

rem --- 2) ambiente virtuale, dipendenze, icona, compilazione
if exist ".venv-build\Scripts\python.exe" goto venvok
echo [1/4] Creo l'ambiente virtuale...
%PY% -m venv .venv-build
if errorlevel 1 goto fail
:venvok
set "VPY=%cd%\.venv-build\Scripts\python.exe"
echo [2/4] Installo le dipendenze (la prima volta servono alcuni minuti)...
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 goto fail
"%VPY%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
echo [3/4] Creo l'icona...
"%VPY%" tools\make_icon.py
if errorlevel 1 goto fail
echo [4/4] Compilo con PyInstaller (alcuni minuti)...
"%VPY%" -m PyInstaller --noconfirm --clean --name RadarUsato --windowed %MODE% --icon assets\radar.ico --add-data "web;web" --collect-submodules app --collect-submodules uvicorn --hidden-import pystray._win32 %EXTRA% launcher.py
if errorlevel 1 goto fail

echo.
echo ==================================================
echo  FATTO. Eseguibile creato in:
if "%MODE%"=="--onedir" goto okdir
echo    %cd%\dist\RadarUsato.exe
goto okend
:okdir
echo    %cd%\dist\RadarUsato\RadarUsato.exe
:okend
echo.
echo  Collaudo consigliato: lancialo con l'opzione --selftest
echo ==================================================
pause
exit /b 0

:notextracted
echo ERRORE: non trovo i file del progetto accanto a build.bat.
echo Hai aperto build.bat dall'interno dello zip? Estrai TUTTO lo zip in una cartella
echo (tasto destro sullo zip - Estrai tutto) e rilancia build.bat da li'.
goto end1

:nopython
echo ERRORE: Python non e' installato (o non e' nel PATH).
echo  1. Scaricalo da https://www.python.org/downloads/  (versione 3.12, 64 bit)
echo  2. Nell'installer spunta "Add python.exe to PATH" e poi "Install Now"
echo  3. Chiudi questa finestra e rilancia build.bat
echo.
echo Se Python e' gia' installato ma vedi questo messaggio: Impostazioni - App -
echo Impostazioni app avanzate - Alias di esecuzione app, e DISATTIVA "python.exe"
echo e "python3.exe" (sono finti collegamenti al Microsoft Store).
goto end1

:badpython
echo ERRORE: serve Python 3.10 o successivo a 64 bit. Versione trovata:
%PY% --version
echo Installa Python 3.12 a 64 bit da https://www.python.org/downloads/
goto end1

:fail
echo.
echo ERRORE: la compilazione si e' interrotta (leggi i messaggi qui sopra).
echo Se non ti e' chiaro, fai una foto o copia le ultime righe e mandale a chi ti assiste.

:end1
echo.
pause
exit /b 1
