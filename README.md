# Portafoglio: l'app spese (codice)

Funziona solo su questo PC. Durante lo sviluppo usa solo **dati fittizi**. I dati veri, il database e le chiavi stanno in `%LOCALAPPDATA%\Portafoglio\`, mai qui dentro.

## Struttura

| Cartella | Cosa contiene |
|---|---|
| `motore/` | Il motore Python (FastAPI + database cifrato SQLCipher). Codice in `src/portafoglio/`, test in `tests/` |
| `interfaccia/` | L'interfaccia React + Vite + TypeScript |
| `controlla.ps1` | Esegue tutti i controlli: stile, tipi e test di motore e interfaccia |

## Portafoglio come programma (fase 10)

- **Installare** (una volta, e di nuovo dopo ogni aggiornamento dell'app), lo fa Leonardo:
  ```powershell
  powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\installa.ps1"
  ```
  Compila l'interfaccia, crea l'icona e mette **Portafoglio** sul desktop e nel menu Start. Con `-Rimuovi` toglie i collegamenti; i dati restano.
- **Aprire:** doppio clic sull'icona.
  - Si apre una finestra propria (Chrome in modalità app, con un profilo separato in `%LOCALAPPDATA%\Portafoglio\finestra`), senza barra degli indirizzi e senza finestre di PowerShell.
  - Il motore si accende con la finestra e si spegne quando la chiudi.
- **Sicurezza dell'avvio:** il motore scrive un segreto casuale in `%LOCALAPPDATA%\Portafoglio\motore.json` e l'avvio gli chiede una firma (HMAC). Se sulla porta 8765 risponde un altro programma, la finestra non si apre: potrebbe essere una pagina che imita l'app per rubare la password.
- **Backup:** la cartella dei backup ha solo i permessi dell'utente e di SYSTEM (`icacls` a ogni backup, poi verificati). Il backup si ferma se la cartella è di un altro account, passa per un collegamento o contiene file non dell'utente.
- **Tentativi sbagliati:** il contatore sta in `chiavi.json` e anche nella memoria del motore acceso, che usa il più alto dei due. Chi gira con lo stesso utente può comunque riscrivere il file: la difesa vera è Argon2, lento per ogni tentativo.
- **Token di sessione:** a ogni avvio il motore ricava dal suo segreto un token. La finestra si apre su `/api/sessione?t=<token>`, il motore lo cambia in un cookie `HttpOnly` e `SameSite=Strict` e toglie il token dall'indirizzo. Tutte le API (tranne `/api/salute`) senza quel cookie rispondono 401: un altro programma del PC, o un altro account Windows, non può leggere i dati anche se l'app è sbloccata.
- **Backup cifrato** in `D:\Backup Portafoglio` (`PORTAFOGLIO_BACKUP` per le prove):
  - **Quando:** uno subito dopo aver impostato la password, poi uno a settimana (allo sblocco o di notte), più "Fai un backup adesso" in Impostazioni > Privacy. Si tengono gli ultimi 8.
  - **Contenuto:** zip con il database (copia coerente, **cifrata**) e le buste della chiave; si apre solo con la password o con la chiave di recupero.
  - **Ripristino:** tiene da parte i file attuali in "prima del ripristino ..." e **tiene la password di oggi**: la chiave dei dati è la stessa per tutta l'installazione, quindi una vecchia password non torna mai valida e i tentativi sbagliati non si azzerano.
- Lo stack prevedeva Tauri; Leonardo ha scelto (26/10) la finestra leggera, perché Tauri richiede Rust e i Build Tools C++ (7-8 GB). Si può passare a Tauri più avanti.

## Avviare (sviluppo)

```powershell
# motore, solo su http://127.0.0.1:8765
motore\.venv\Scripts\python -m portafoglio.web
# interfaccia, su http://127.0.0.1:5173 (passa le richieste /api al motore)
cd interfaccia; npm run dev
```

## Provare l'app con i dati di prova (fase 4)

Il modo più semplice è un solo comando: apre il motore e l'interfaccia in due finestre, poi il browser.

```powershell
powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\avvia-prova.ps1"
```

Oppure a mano. In PowerShell i programmi della cartella corrente si lanciano con `.\` davanti, cioè `.\motore\.venv\Scripts\python`:

```powershell
$env:PORTAFOGLIO_CHIAVE = "sviluppo-solo-dati-di-prova"   # solo per lo sviluppo: la password vera arriva nella fase 5
motore\.venv\Scripts\python -m portafoglio.sviluppo           # crea %LOCALAPPDATA%\Portafoglio\sviluppo.db dai file finti
motore\.venv\Scripts\python -m portafoglio.web                # motore su http://127.0.0.1:8765
cd interfaccia; npx vite                                      # interfaccia su http://127.0.0.1:5173
# si entra con il token di sessione (senza, le API rispondono 401):
motore\.venv\Scripts\python -c "from portafoglio.avvio import indirizzo_di_accesso; print(indirizzo_di_accesso('http://127.0.0.1:5173'))"
```

Gli screenshot delle schermate sono in `..\immagini\app\`.

## Usare il database vero (fase 5)

Senza `PORTAFOGLIO_CHIAVE` il motore usa il flusso vero:
- al primo avvio chiede di **impostare la password**, che deve essere mista e lunga almeno 12 caratteri (dal 27/10; una password già impostata più corta apre ancora), e mostra **una sola volta** la chiave di recupero;
- i file stanno in `%LOCALAPPDATA%\Portafoglio\`: `portafoglio.db` (cifrato) e `chiavi.json` (le "buste" della chiave).
- Senza `chiavi.json` e senza la chiave di recupero il database non si apre più: va incluso nel backup (fase 10).

Il database vero parte vuoto: i conti si aggiungono collegando una banca (fase 6, sotto).

## Collegare la banca di prova (fase 6, sandbox di Enable Banking)

- La chiave `.pem` resta in `Documents\chiavi-enable-banking\<ID applicazione>.pem`: il motore la legge solo per firmare le richieste.
  Per usarne un'altra: `PORTAFOGLIO_EB_CHIAVE` (percorso) e `PORTAFOGLIO_EB_APP_ID`.
- In Impostazioni > Conti > **Collega una banca**: paese Finlandia, "Cerca le banche", banca **Mock ASPSP**, "Apri la banca".
- Nella pagina che si apre autorizza con le credenziali di prova proposte dalla banca finta.
- Alla fine il browser va su `https://localhost:8443/...` e mostra un errore: è normale. **Copia l'indirizzo dalla barra** e incollalo nell'app, poi "Conferma il collegamento" (entro 15 minuti).
- L'app crea i conti, scarica i movimenti dal 1° gennaio (o quelli che la banca concede) e allinea il saldo a quello della banca. "Aggiorna adesso" scarica i nuovi; "Scollega" revoca il consenso e tiene i movimenti.

## Aggiornamento del lunedì e report (fase 7)

- **Report:** schermata "Report del lunedì". Ogni PDF si salva in `Documenti\Portafoglio\Report\Report AAAA-MM-GG.pdf`, con la data del lunedì; per le prove la cartella si cambia con `PORTAFOGLIO_REPORT`.
- **Attivare l'aggiornamento automatico** (una volta sola, lo fa Leonardo):
  ```powershell
  powershell -ExecutionPolicy Bypass -File "C:\portafoglio\app\pianifica.ps1"
  ```
  - Crea l'operazione pianificata "Portafoglio - aggiornamento del lunedi": lunedì alle 03:00, risveglia il PC, parte appena possibile se era spento.
  - Gira solo per il tuo utente e senza privilegi.
  - Con `-Rimuovi` in fondo la toglie.
  - Perché il PC si svegli dalla sospensione, nelle Opzioni risparmio energia deve essere attivo "Consenti timer di riattivazione".
- **Notte con la password attiva:** `python -m portafoglio.notturno` non può aprire il database.
  - Scarica i movimenti e li chiude nella cassetta `%LOCALAPPDATA%\Portafoglio\posta\*.bin`, cifrata con la chiave pubblica X25519.
  - Allo sblocco, l'app li importa e crea i PDF delle settimane mancanti, al massimo 8.
- **Senza password:** fa tutto subito, alle 03:00.
- **Registro:** `notturno.log` contiene solo l'esito e il numero di conti, mai importi o descrizioni.
- **Prove accanto all'app aperta:** motore su un'altra porta e `PORTAFOGLIO_MOTORE=http://127.0.0.1:8766 npx vite --port 5174`.

## Cosa hai comprato: email degli ordini (fase 8)

- **Dove:** Impostazioni > File ed email > **Email degli ordini online**.
  - Aggiungi una casella con indirizzo e **password per le app** (Gmail: serve la verifica in due passaggi, poi myaccount.google.com/apppasswords).
  - Il server IMAP viene proposto in automatico per Gmail, Outlook/Hotmail, Libero, iCloud, Yahoo e Virgilio.
- **Cosa legge:** solo le email della Posta in arrivo con parole d'ordine nell'oggetto (ordine, order, conferma, acquisto, ricevuta, receipt).
  - In sola lettura (`BODY.PEEK`), senza segnarle come lette, al massimo 200 per volta.
  - Connessione TLS con il certificato del server verificato.
- **Come capisce l'ordine:**
  1. prima cerca i dati schema.org (JSON-LD o microdata);
  2. altrimenti usa il modello locale di Ollama (`qwen2.5:7b-instruct`, solo su 127.0.0.1; si cambia con `PORTAFOGLIO_MODELLO`).
  - Si salvano solo negozio, data, totale e articoli: il testo dell'email mai.
- **Abbinamento:** stesso importo, da 0 a 10 giorni dopo l'ordine; se ci sono più candidati vince quello che nomina il negozio.
  - Gli articoli compaiono sotto il movimento in "Conti e movimenti" e nelle spese più alte del report.
- **Quando legge:** "Aggiorna adesso", dopo lo sblocco (in sottofondo), di notte se non c'è la password. "Leggi adesso" lo fa subito.
- **Dati di prova:** non pubblicati. I test che leggono i file di esempio di `motore/tests/file/` vengono saltati (vedi `motore/tests/conftest.py`).

## Esportazioni (fase 9)

- **Dove:** Impostazioni > File ed email > **Esporta i mesi**.
  - Scegli i mesi, cosa includere (riepilogo, movimenti, grafici, acquisti online, categorie e regole) e il tipo di file.
  - Il file va in `Documenti\Portafoglio\Esportazioni` (`PORTAFOGLIO_ESPORTAZIONI` per le prove) e si apre con "Apri il file".
- **Formati:**
  - **PDF:** riepilogo, barre per categoria e settimana, movimenti con gli articoli comprati.
  - **Excel:** un foglio per mese, riepilogo, acquisti, regole e grafici veri.
  - **CSV:** solo movimenti; `;`, virgola decimale, UTF-8 con BOM, per Excel italiano.
  - **LibreOffice (.ods):** solo tabelle, importi in euro.
  - **Google Fogli:** spento, perché manderebbe i dati a Google (solo se lo chiede Leonardo).
- **Sicurezza:** descrizioni e articoli arrivano da banche ed email, quindi nessun testo diventa mai una formula. Nel CSV un apostrofo davanti a `= + - @`; in Excel e ODS sono celle di testo. Si scaricano solo i file della cartella delle esportazioni.

## Controllare

```powershell
powershell -ExecutionPolicy Bypass -File controlla.ps1
```

## Prima installazione

```powershell
cd motore; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
cd ..\interfaccia; npm ci
```

Le versioni esatte sono fissate in `motore/requirements-lock.txt` e `interfaccia/package-lock.json`.
