# Registra (o toglie) l'aggiornamento automatico del lunedì nell'Utilità di pianificazione di Windows.
# Lo lancia Leonardo, una volta sola:
#   powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\pianifica.ps1"
# Per toglierlo:
#   powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\pianifica.ps1" -Rimuovi
# Giorno e ora si possono scegliere (anche dall'app, Impostazioni > Aggiornamento):
#   ... pianifica.ps1 -Giorno Wednesday -Ora 20:30
param(
  [switch]$Rimuovi,
  [ValidateSet('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')][string]$Giorno = 'Monday',
  [ValidatePattern('^([01]\d|2[0-3]):(00|15|30|45)$')][string]$Ora = '03:00'
)

$nome = 'Portafoglio - aggiornamento del lunedi'

if ($Rimuovi) {
  Unregister-ScheduledTask -TaskName $nome -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "Aggiornamento del lunedi tolto."
  return
}

$motore = Join-Path $PSScriptRoot 'motore'
$python = Join-Path $motore '.venv\Scripts\pythonw.exe'   # pythonw: nessuna finestra nera di notte
if (-not (Test-Path $python)) { throw "Non trovo $python : installa prima il motore (vedi README)." }

$azione = New-ScheduledTaskAction -Execute $python -Argument '-m portafoglio.notturno' -WorkingDirectory $motore
$quando = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Giorno -At $Ora
# WakeToRun: risveglia il PC dalla sospensione. StartWhenAvailable: se era spento, parte appena si riaccende.
$opzioni = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -RunOnlyIfNetworkAvailable `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
# Solo il tuo utente, senza privilegi di amministratore e senza salvare la tua password di Windows.
$chi = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $nome -Action $azione -Trigger $quando -Settings $opzioni -Principal $chi `
  -Description "Portafoglio: scarica i movimenti e crea il report del lunedi (solo su questo PC)." -Force | Out-Null

Write-Host "Fatto: ogni settimana ($Giorno alle $Ora) Portafoglio si aggiorna da solo."
Write-Host "Per il risveglio dalla sospensione, in Opzioni risparmio energia deve essere attivo 'Consenti timer di riattivazione'."
