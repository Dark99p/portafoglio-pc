# Avvia l'app con i dati di prova: motore e interfaccia in due finestre, poi apre il browser.
# Uso: powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\avvia-prova.ps1"
$cartella = $PSScriptRoot

$motore = "Set-Location -LiteralPath '$cartella'; " +
  "`$env:PORTAFOGLIO_CHIAVE = 'sviluppo-solo-dati-di-prova'; " +
  ".\motore\.venv\Scripts\python -m portafoglio.sviluppo; " +
  ".\motore\.venv\Scripts\python -m portafoglio.web"
Start-Process powershell -ArgumentList '-NoExit', '-Command', $motore

$interfaccia = "Set-Location -LiteralPath '$cartella\interfaccia'; npx vite --host 127.0.0.1 --port 5173"
Start-Process powershell -ArgumentList '-NoExit', '-Command', $interfaccia

Start-Sleep -Seconds 8
# Si entra con il token di sessione del motore appena acceso (le API senza token rispondono 401)
$indirizzo = & "$cartella\motore\.venv\Scripts\python" -c "from portafoglio.avvio import indirizzo_di_accesso; print(indirizzo_di_accesso('http://127.0.0.1:5173'))"
Start-Process $indirizzo
