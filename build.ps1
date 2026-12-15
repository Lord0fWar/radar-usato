<#
  Compila RadarUsato.exe (PyInstaller, un solo file, senza console).
  Uso (PowerShell):   .\build.ps1            -> dist\RadarUsato.exe
                      .\build.ps1 -OneDir    -> cartella dist\RadarUsato\ (avvio più rapido, meno falsi positivi antivirus)
                      .\build.ps1 -Lite      -> senza Playwright/Facebook (exe molto più piccolo)
  Requisiti: Windows 10/11 a 64 bit e Python 3.11 o 3.12 a 64 bit (python.org, con «Add to PATH»).
#>
param([switch]$OneDir, [switch]$Lite)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# NB: il "python" del Microsoft Store senza Python installato non è un vero Python: lo si riconosce perché non esegue codice
try { $bits = & python -c "import struct;print(struct.calcsize('P')*8)" 2>$null } catch { $bits = $null }
if ($bits -ne "64") { throw "Python 3.10+ a 64 bit non trovato. Installalo da https://www.python.org/downloads/ (con Add to PATH). Se è già installato, disattiva gli alias python.exe/python3.exe in Impostazioni > App > Impostazioni app avanzate > Alias di esecuzione app." }

if (-not (Test-Path .venv-build)) { & python -m venv .venv-build }
$py = Join-Path $PSScriptRoot ".venv-build\Scripts\python.exe"

& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r requirements.txt pyinstaller --quiet
& $py tools\make_icon.py

$mode = if ($OneDir) { "--onedir" } else { "--onefile" }
$pyiArgs = @("--noconfirm", "--clean", "--name", "RadarUsato", "--windowed", $mode,
          "--icon", "assets\radar.ico",
          "--add-data", "web;web",                    # dashboard (su Windows il separatore è ;)
          "--collect-submodules", "app",              # gli adapter si caricano dinamicamente
          "--collect-submodules", "uvicorn",
          "--hidden-import", "pystray._win32")
if ($Lite) { $pyiArgs += @("--exclude-module", "playwright") } else { $pyiArgs += @("--collect-all", "playwright") }
& $py -m PyInstaller @pyiArgs launcher.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller è fallito." }

if ($OneDir) { Write-Host "`nFatto: dist\RadarUsato\RadarUsato.exe" -ForegroundColor Green }
else         { Write-Host "`nFatto: dist\RadarUsato.exe" -ForegroundColor Green }
Write-Host "Collaudo consigliato: dist\RadarUsato.exe --selftest"
