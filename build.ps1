# Script PowerShell para preparar entorno virtual y compilar OptiCheck.exe en Windows
$ErrorActionPreference = "Stop"

Write-Host "=== OptiCheck - Compilación a .exe ===" -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    Write-Host "Creando entorno virtual .venv..." -ForegroundColor Yellow
    python -m venv .venv
}

$venvPy = ".\.venv\Scripts\python.exe"
Write-Host "Instalando dependencias desde requirements.txt..." -ForegroundColor Yellow
& $venvPy -m pip install --upgrade pip
& $venvPy -m pip install -r requirements.txt

Write-Host "Compilando ejecutable con PyInstaller..." -ForegroundColor Yellow
& $venvPy -m PyInstaller --clean --noconfirm build_exe.spec

Write-Host ""
Write-Host "Compilación completada exitosamente." -ForegroundColor Green
Write-Host "Ejecutable generado en: .\dist\OptiCheck.exe" -ForegroundColor Green

