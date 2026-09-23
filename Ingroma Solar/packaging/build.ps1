# Empaqueta la app de escritorio (Etapa 12).
#
# Uso:
#   .\packaging\build.ps1               # solo genera dist\IngromaSolar (PyInstaller)
#   .\packaging\build.ps1 -Installer    # ademas compila el instalador con Inno Setup
#
# Requiere el entorno virtual activado con el extra `build` instalado:
#   pip install -e ".[build,ui]"

param(
    [switch]$Installer
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot

try {
    Write-Host "Empaquetando con PyInstaller..."
    python -m PyInstaller packaging\ingroma_solar.spec --noconfirm --clean

    if ($Installer) {
        $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if (-not $iscc) {
            Write-Warning "No se encontro Inno Setup (ISCC.exe) en el PATH."
            Write-Warning "Instalalo desde https://jrsoftware.org/isinfo.php y volve a correr con -Installer."
        }
        else {
            Write-Host "Compilando el instalador con Inno Setup..."
            & $iscc.Source packaging\installer.iss
        }
    }

    Write-Host "Listo. Ejecutable en dist\IngromaSolar\IngromaSolar.exe"
}
finally {
    Pop-Location
}
