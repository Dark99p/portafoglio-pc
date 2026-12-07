# Installa Portafoglio come programma: interfaccia compilata, icona, collegamenti sul desktop e nel menu Start.
# Lo lancia Leonardo, una volta sola (e di nuovo dopo gli aggiornamenti dell'app):
#   powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\installa.ps1"
# Per togliere i collegamenti (i dati restano):
#   powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\installa.ps1" -Rimuovi
param([switch]$Rimuovi)
$ErrorActionPreference = 'Stop'

$nome = 'Portafoglio'
$desktop = [Environment]::GetFolderPath('Desktop')
$start = Join-Path ([Environment]::GetFolderPath('Programs')) $nome
$collegamenti = @((Join-Path $desktop "$nome.lnk"), (Join-Path $start "$nome.lnk"))

if ($Rimuovi) {
  $collegamenti | ForEach-Object { if (Test-Path $_) { Remove-Item $_ -Confirm:$false } }
  if (Test-Path $start) { Remove-Item $start -Recurse -Confirm:$false }
  Write-Host "Collegamenti tolti. I tuoi dati (in $env:LOCALAPPDATA\Portafoglio) non sono stati toccati."
  return
}

$motore = Join-Path $PSScriptRoot 'motore'
$pythonw = Join-Path $motore '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "Non trovo $pythonw : installa prima il motore (vedi README)." }

Write-Host "1/3 Compilo l'interfaccia..."
Push-Location (Join-Path $PSScriptRoot 'interfaccia')
try { npm run build | Out-Null; if ($LASTEXITCODE -ne 0) { throw "Compilazione dell'interfaccia non riuscita." } } finally { Pop-Location }

Write-Host "2/3 Creo l'icona..."
$icona = Join-Path $env:LOCALAPPDATA 'Portafoglio\portafoglio.ico'
& (Join-Path $motore '.venv\Scripts\python.exe') -m portafoglio.icona $icona | Out-Null

Write-Host "3/3 Creo i collegamenti (desktop e menu Start)..."
New-Item -ItemType Directory -Force $start | Out-Null
$shell = New-Object -ComObject WScript.Shell
foreach ($percorso in $collegamenti) {
  $lnk = $shell.CreateShortcut($percorso)
  $lnk.TargetPath = $pythonw
  $lnk.Arguments = '-m portafoglio.avvio'
  $lnk.WorkingDirectory = $motore
  $lnk.IconLocation = "$icona,0"
  $lnk.Description = 'Portafoglio: le tue spese, solo su questo PC'
  $lnk.Save()
}
Write-Host "Fatto: trovi 'Portafoglio' sul desktop e nel menu Start."
