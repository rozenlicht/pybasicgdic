# Build PyBasicGDIC.exe (Windows x64) and a .zip in dist/.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$Version = $env:PYBASICGDIC_VERSION
if (-not $Version) { $Version = (python tools/release_version.py).Trim() }

python -m pip install -e ".[packaging]"
python -m PyInstaller packaging/PyBasicGDIC.spec --noconfirm --clean

$Zip = "dist/PyBasicGDIC-$Version-windows-x64.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Compress-Archive -Path "dist/PyBasicGDIC" -DestinationPath $Zip
Write-Host "built $Zip"
