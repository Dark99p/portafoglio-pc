# Esegue tutti i controlli automatici del progetto. Si ferma al primo errore.
# Uso: powershell -ExecutionPolicy Bypass -File controlla.ps1
$ErrorActionPreference = "Stop"
$radice = $PSScriptRoot
$py = Join-Path $radice "motore\.venv\Scripts\python.exe"

function Passo($nome, $cartella, [scriptblock]$comando) {
    Write-Host "== $nome" -ForegroundColor Cyan
    Push-Location $cartella
    try {
        & $comando
        if ($LASTEXITCODE -ne 0) { throw "$nome non è passato (codice $LASTEXITCODE)" }
    } finally { Pop-Location }
}

$motore = Join-Path $radice "motore"
$ui = Join-Path $radice "interfaccia"
Passo "ruff (stile Python)" $motore { & $py -m ruff check src tests }
Passo "pyright (tipi Python)" $motore { & $py -m pyright src tests }
Passo "pytest (test del motore)" $motore { & $py -m pytest -q }
Passo "oxlint (stile interfaccia)" $ui { npm run lint --silent }
Passo "tsc (tipi interfaccia)" $ui { npx tsc -b }
Passo "vitest (test interfaccia)" $ui { npx vitest --run }
Write-Host "Tutti i controlli sono passati." -ForegroundColor Green
