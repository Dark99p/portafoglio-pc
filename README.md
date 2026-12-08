# Portafoglio for PC

> A private personal-finance app that runs entirely on your own computer: bank sync, automatic categorisation,
> weekly PDF reports and online-order matching — with an encrypted database and no cloud.

I use it every week to see where my money goes. Bank data, the database and the keys live only in
`%LOCALAPPDATA%\Portafoglio\` on the PC of the user — never in this repository.

## Screenshots

Taken in **demo mode**: every account and transaction below is invented by the built-in test-data generator.

![Overview: total balance, monthly income and spending, spending by category](docs/screenshots/pc-overview.png)
![Month page: spending compared with the previous month, day by day](docs/screenshots/pc-months.png)

## Features

- **Bank sync (PSD2 open banking)** through [Enable Banking](https://enablebanking.com): accounts and transactions
  downloaded automatically, plus manual CSV/Excel import for other banks
- **Automatic categorisation** with editable rules
- **Monday report** — a PDF of the past week, generated overnight by a scheduled task (the PC wakes up, downloads
  the new transactions and writes the report)
- **Online orders** — reads order-confirmation emails (IMAP, read-only) and attaches the purchased items to the
  matching bank transaction. Uses schema.org data when present, otherwise a **local LLM via Ollama**; only shop,
  date, total and items are stored, never the email text
- **Exports** to PDF, Excel (with real charts), CSV and LibreOffice
- **Encrypted backups** every week, keeping the last 8
- Sync with the [Android app](https://github.com/Dark99p/portafoglio-android)

## Security model

| Threat | Defence |
|---|---|
| Stolen database file | SQLCipher encryption; the key is wrapped with **Argon2** from the user password, plus a one-time recovery key |
| Password guessing | Argon2 makes each attempt slow; failed attempts are counted |
| Another program on the PC calling the API | Local API bound to `127.0.0.1`, protected by a per-launch session token turned into an `HttpOnly`, `SameSite=Strict` cookie; every other request gets 401 |
| A fake app on the same port stealing the password | The launcher challenges the engine with an **HMAC** signature before opening the window |
| Overnight sync while the database is locked | New transactions are sealed with an **X25519** public key and imported at the next unlock |
| Spreadsheet formula injection from bank or email text | No text ever becomes a formula in CSV, Excel or ODS exports |
| Backup tampering | Backup folder restricted to the user and SYSTEM (`icacls`), checked on every run |

## Architecture

```mermaid
flowchart LR
    UI[React + TypeScript UI] -- "HTTP 127.0.0.1 + session cookie" --> API[FastAPI engine]
    API --> DB[(SQLCipher database)]
    API --> EB[Enable Banking API]
    API --> IMAP[Email inbox · IMAP read-only]
    API --> LLM[Ollama · local LLM]
    API --> R[PDF reports and exports]
    API --> S[Encrypted snapshot to the Android app]
```

| Folder | Contents |
|---|---|
| `motore/` | Python engine: FastAPI, SQLCipher, bank sync, reports, email parsing. Code in `src/portafoglio/`, tests in `tests/` |
| `interfaccia/` | React + Vite + TypeScript UI |
| `installa.ps1` | Builds the UI and adds a desktop icon; the app opens in its own window (Chrome app mode) |
| `pianifica.ps1` | Creates the Monday-night scheduled task |
| `controlla.ps1` | Runs every check: lint, types, engine and UI tests |

## Quality

- **391 automated tests** for the engine (pytest + Hypothesis), plus UI tests with Vitest
- Lint and type checks for both parts in one command: `controlla.ps1`
- Exact dependency versions pinned in `motore/requirements-lock.txt` and `interfaccia/package-lock.json`

## Tech stack

Python · FastAPI · SQLCipher · Argon2 · X25519 · pytest + Hypothesis · React · TypeScript · Vite · Ollama · Enable Banking API · PowerShell

## Getting started

```powershell
cd motore; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
cd ..\interfaccia; npm ci
cd ..; powershell -ExecutionPolicy Bypass -File controlla.ps1
```

Run it in development:

```powershell
motore\.venv\Scripts\python -m portafoglio.web     # engine on http://127.0.0.1:8765
cd interfaccia; npm run dev                          # UI on http://127.0.0.1:5173
```

On first start the app asks you to set a password (at least 12 mixed characters) and shows the recovery key once.
To try it without a real bank, `python -m portafoglio.sviluppo` builds a development database from generated fake
statements, and the Enable Banking sandbox ("Mock ASPSP") can be used for the bank connection.

The code is published **without sample data**: the tests that read example files from `motore/tests/file/` are skipped
(see `motore/tests/conftest.py`).

## How it was built

This is an **AI-assisted project**. I came up with the idea and the requirements (local only, encrypted, weekly
report), discussed the technical choices — for example a lightweight window instead of Tauri, to avoid an 8 GB toolchain —
directed [Claude Code](https://claude.com/claude-code) through prompts and tested each phase with real use, reporting
bugs and missing features. The code was written by Claude Code under that direction.

## License

[MIT](LICENSE) © 2026 Leonardo Pisana
