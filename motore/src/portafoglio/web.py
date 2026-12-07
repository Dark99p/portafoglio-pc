"""Motore web locale: risponde solo a questo PC (127.0.0.1)."""

import hashlib
import hmac
import io
import json
import os
import re
import secrets
import subprocess
import tempfile
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

import segno
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlcipher3 import dbapi2 as sqlcipher
from starlette.concurrency import run_in_threadpool

from portafoglio import (
    __version__,
    backup,
    cassaforte,
    collegamento,
    enable_banking,
    esportazioni,
    formati,
    notturno,
    posta_ordini,
    servizi,
    syncthing,
    telefono,
)
from portafoglio import syncthing as _syncthing
from portafoglio.acquisti import articoli_dei_movimenti
from portafoglio.cartelle import cartella_dati
from portafoglio.cartelle import cartella_esportazioni as _cartella_esportazioni
from portafoglio.cartelle import cartella_report as _cartella_report
from portafoglio.cartelle import cartella_telefono as _cartella_telefono
from portafoglio.casi_uso import categorie as casi_categorie
from portafoglio.casi_uso import conti as casi_conti
from portafoglio.casi_uso import movimenti as casi_movimenti
from portafoglio.casi_uso import regole_utente
from portafoglio.casi_uso.errori import Conflitto, ErroreApp, NonTrovato
from portafoglio.database import ChiaveErrata, apri_database
from portafoglio.importazione import importa_file
from portafoglio.lettori import FormatoNonRiconosciuto
from portafoglio.modello import estrai_con_modello
from portafoglio.pdf import crea_report_mancanti, scrivi_pdf_esportazione
from portafoglio.pianificazione import (  # noqa: F401  (anche reimportati per chi li usa da portafoglio.web)
    GIORNI_INGLESI,
    NOME_OPERAZIONE,
    PIANIFICA,
    _prossimo_lunedi,
    esegui_pianifica,
    leggi_pianificazione,
    operazione_pianificata,
    pianificazione_da_byte,
    pianificazione_da_xml,
    prossimo_aggiornamento,
)
from portafoglio.report import elenco_report, lunedi_di, report_settimana
from portafoglio.scrittura import scrivi_atomico

INDIRIZZO = "127.0.0.1"
PORTA = 8765
# Token di sessione (review 26/10, punto 1): l'intestazione X-Portafoglio ferma le pagine web, non i programmi del PC.
# L'avvio apre /api/sessione?t=<token>, il motore lo cambia in questo cookie; tutte le altre /api lo richiedono.
COOKIE_SESSIONE = "portafoglio_sessione"
_SENZA_SESSIONE = frozenset({"/api/salute", "/api/sessione"})
DIMENSIONE_MASSIMA_FILE = 10 * 1024 * 1024  # 10 MB: un estratto conto è molto più piccolo
_MESE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_COLORE = r"^#[0-9a-fA-F]{6}$"

Apri = Callable[[], sqlcipher.Connection]


class AppBloccata(Exception):
    """La cassaforte esiste ma non è stata ancora aperta con la password."""


class DatabaseBloccato(Exception):
    """Database mancante o chiave non disponibile/sbagliata."""


def apri_sviluppo() -> sqlcipher.Connection:
    """Fase 4: database di sviluppo con i dati di prova. La password vera arriva nella fase 5."""
    chiave = os.environ.get("PORTAFOGLIO_CHIAVE")
    percorso = cartella_dati() / "sviluppo.db"
    if not chiave or not percorso.exists():
        raise DatabaseBloccato
    return apri_database(percorso, chiave)


class Password(BaseModel):
    password: str = Field(max_length=200)


class Sblocco(BaseModel):
    password: str | None = Field(default=None, max_length=200)


class CambioPassword(BaseModel):
    vecchia: str = Field(max_length=200)
    nuova: str = Field(max_length=200)


class Recupero(BaseModel):
    chiave_recupero: str = Field(max_length=60)
    nuova: str = Field(max_length=200)


class NuovaPassword(BaseModel):
    nuova: str = Field(max_length=200)


class DispositiviSyncthing(BaseModel):
    dispositivi: list[Annotated[str, Field(min_length=7, max_length=80, pattern=r"^[A-Z0-9-]+$")]] = Field(max_length=20)


class CartellaTelefono(BaseModel):
    cartella: str = Field(min_length=3, max_length=500)


class CambioCategoria(BaseModel):
    categoria: str | None = Field(max_length=40)
    crea_regola: bool = False


class NuovaRegola(BaseModel):
    testo: str = Field(min_length=1, max_length=80)
    categoria: str = Field(max_length=40)


class NuovaCategoria(BaseModel):
    nome: str = Field(min_length=1, max_length=40)
    colore: str = Field(pattern=_COLORE)
    parole: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(default=[], max_length=50)


class CambioColore(BaseModel):
    colore: str = Field(pattern=_COLORE)


class NuovoCollegamento(BaseModel):
    banca: str = Field(min_length=1, max_length=120)
    paese: str = Field(pattern=r"^[A-Z]{2}$")


class Esportazione(BaseModel):
    mesi: list[Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]] = Field(max_length=36)
    parti: list[Literal["riepilogo", "movimenti", "grafici", "acquisti", "categorie"]] = Field(max_length=5)
    formato: Literal["pdf", "xlsx", "csv", "ods"]  # Google Fogli no: manderebbe i dati fuori dal PC


# L'interfaccia compilata (npm run build): la serve il motore stesso, dalla stessa origine delle API.
INTERFACCIA = Path(__file__).resolve().parents[3] / "interfaccia" / "dist"
# Stili in linea ammessi (React li usa negli attributi style); script, frame e oggetti solo dall'app stessa o da nessuno.
_SICUREZZA = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

_TIPI_ESPORTAZIONE = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".csv": "text/csv; charset=utf-8",
}


class Pianificazione(BaseModel):
    giorno: int = Field(ge=0, le=6, strict=True)  # 0 = lunedì
    ora: str = Field(pattern=r"^([01]\d|2[0-3]):(00|15|30|45)$")


class SceltaBackup(BaseModel):
    nome: str = Field(max_length=120)


class NuovaCasella(BaseModel):
    indirizzo: str = Field(pattern=r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$", max_length=254)
    password: str = Field(min_length=1, max_length=200)
    server: str | None = Field(default=None, pattern=r"^[A-Za-z0-9.-]{1,190}$")
    porta: int = Field(default=993, ge=1, le=65535)


class Ritorno(BaseModel):
    indirizzo: str = Field(max_length=4000)


# Massimo PSD2: 180 giorni (15552000 s). Un giorno di margine: se l'orologio del PC è avanti la banca rifiuta (422).
DURATA_CONSENSO = timedelta(days=179)
SCOLLEGA_TELEFONO = "telefono-da-scollegare"  # segno lasciato da un ripristino: al prossimo sblocco si scollega il telefono
DURATA_ATTESA = 15 * 60  # secondi per completare l'autorizzazione nel browser


def _cliente_vero() -> enable_banking.ClienteEB:
    return enable_banking.ClienteEB(enable_banking.app_id(), enable_banking.percorso_chiave())


class CambioConto(BaseModel):
    nome: str | None = Field(default=None, max_length=40)
    colore: str | None = Field(default=None, pattern=_COLORE)
    risparmio: bool | None = None  # conto di risparmio: nel patrimonio sì, nei grafici delle spese no


def _mese(testo: str) -> tuple[int, int]:
    if not _MESE.match(testo):
        raise HTTPException(422, "Mese non valido: usa il formato AAAA-MM.")
    return int(testo[:4]), int(testo[5:])



def _db(richiesta: Request) -> Iterator[sqlcipher.Connection]:
    """Una connessione per richiesta; 423 se l'app è bloccata, 503 se il database non si può aprire."""
    try:
        conn = richiesta.app.state.apri()
    except AppBloccata as errore:
        raise HTTPException(423, "App bloccata") from errore
    except (DatabaseBloccato, ChiaveErrata) as errore:
        raise HTTPException(503, "Database bloccato") from errore
    try:
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlcipher.Connection, Depends(_db)]


def crea_app(
    apri: Apri | None = None, cartella: Path | None = None, banca: Callable[[], Any] = _cliente_vero,
    cartella_report: Path | None = None,
    cartella_esportazioni: Path | None = None,
    cartella_interfaccia: Path | None = None,
    imap: Any = posta_ordini.imap_sicuro,
    modello_ordini: Any = estrai_con_modello,
    cartella_telefono: Path | None = None,
    syncthing: Callable[[], Any] = syncthing.collegato,
) -> FastAPI:
    """apri: database sempre aperto (test, sviluppo). Senza apri e senza PORTAFOGLIO_CHIAVE: flusso vero con la cassaforte.

    banca: crea il client di Enable Banking (nei test, una banca finta).
    """
    app = FastAPI(title="Portafoglio", docs_url=None, redoc_url=None, openapi_url=None)
    sviluppo = apri is None and bool(os.environ.get("PORTAFOGLIO_CHIAVE"))
    dati = cartella or cartella_dati()
    file_chiavi, file_db = dati / "chiavi.json", dati / "portafoglio.db"
    app.state.chiave = None  # chiave dati: solo in memoria, solo dopo lo sblocco
    app.state.segreto = secrets.token_bytes(32)  # identità di questo motore (vedi scrivi_identita)
    attese: dict[str, tuple[str, str, float]] = {}  # state -> (banca, paese, scadenza): autorizzazioni aperte

    def esito_banca(azione: Callable[[], Any]) -> Any:
        try:
            return azione()
        except enable_banking.ChiaveMancante as errore:
            raise HTTPException(404, f"{errore} Mettila in Documents\\chiavi-enable-banking.") from errore
        except enable_banking.ErroreBanca as errore:
            raise HTTPException(502, str(errore)) from errore

    def apri_vero() -> sqlcipher.Connection:
        if app.state.chiave is None:
            raise AppBloccata
        return apri_database(file_db, app.state.chiave)

    app.state.apri = apri or (apri_sviluppo if sviluppo else apri_vero)
    sempre_aperta = apri is not None or sviluppo

    def leggi_email(conn: sqlcipher.Connection) -> dict[str, Any]:
        """Le email degli ordini: un problema delle caselle non ferma mai il resto."""
        try:
            return posta_ordini.leggi_tutte(conn, date.today(), imap=imap, modello=modello_ordini)
        except Exception as errore:  # noqa: BLE001
            return {"caselle": 0, "ordini": 0, "abbinati": 0, "errori": [type(errore).__name__]}

    def email_in_sottofondo() -> None:
        try:
            conn = app.state.apri()
        except Exception:  # noqa: BLE001  (app bloccata di nuovo nel frattempo)
            return
        try:
            leggi_email(conn)
        finally:
            conn.close()

    # --- telefono (fase A8): copia cifrata per l'app Android e modifiche che arrivano da lì ---
    lucchetto_telefono = threading.Lock()  # una sincronizzazione alla volta (lo sblocco, le API e il giro dei 60 secondi)
    app.state.telefono = {"ultima_copia": None, "esito": None, "letto": None, "giro": False}

    def cartella_del_telefono(conn: sqlcipher.Connection) -> Path:
        scelta = conn.execute("SELECT valore FROM impostazioni WHERE chiave = 'telefono_cartella'").fetchone()
        if scelta:
            return Path(bytes(scelta[0]).decode("utf-8"))
        return cartella_telefono or _cartella_telefono()

    def scrivi_copia_telefono(conn: sqlcipher.Connection) -> None:
        if telefono.chiave(conn) is None:
            return
        copie = backup.elenco_backup(backup.cartella_backup()) if not sempre_aperta else []
        file = telefono.scrivi_copia(conn, cartella_del_telefono(conn), date.today(), datetime.now(), copie)
        if file:
            app.state.telefono["ultima_copia"] = datetime.now().isoformat(timespec="seconds")

    def sincronizza_telefono(conn: sqlcipher.Connection) -> dict[str, Any]:
        """Applica le modifiche nuove del telefono, fa quello che chiede, poi riscrive la copia. Non lancia eccezioni."""
        with lucchetto_telefono:
            cartella = cartella_del_telefono(conn)
            try:
                esito = telefono.applica_modifiche(conn, cartella)
                app.state.telefono["letto"] = impronta_dei_file(cartella)
                if "aggiornamento" in esito["richieste"]:
                    try:
                        aggiorna_dalle_banche(conn, "chiesto dal telefono")
                    except enable_banking.ErroreBanca:
                        pass  # già scritto nel registro degli aggiornamenti, che il telefono vede
                if "leggiEmail" in esito["richieste"]:
                    leggi_email(conn)
                scrivi_copia_telefono(conn)
            except Exception as errore:  # noqa: BLE001  (il telefono non deve mai fermare il PC)
                esito = {"applicate": 0, "saltate": [], "richieste": set(), "errore": f"Sincronizzazione non riuscita: {type(errore).__name__}"}
            esito = {**esito, "richieste": sorted(esito["richieste"])}
            app.state.telefono["esito"] = esito
            return esito

    def impronta_dei_file(cartella: Path) -> tuple[tuple[str, float], ...]:
        """Nome e data di ogni file dei dispositivi: se cambia qualcosa, al giro dopo si applicano le modifiche."""
        return tuple((f.name, f.stat().st_mtime) for f in telefono.files_dei_telefoni(cartella))

    def copia_dopo_una_modifica() -> None:
        try:
            conn = app.state.apri()
        except Exception:  # noqa: BLE001  (app bloccata: la copia si scrive al prossimo sblocco)
            return
        try:
            with lucchetto_telefono:
                scrivi_copia_telefono(conn)
        except Exception:  # noqa: BLE001, S110  (una copia mancata si rifà alla modifica dopo o allo sblocco)
            pass
        finally:
            conn.close()

    def giro_del_telefono() -> None:
        """Ogni 60 secondi, ad app sbloccata: se il file del telefono è cambiato, lo applica e riscrive la copia."""
        while True:
            time.sleep(60)
            try:
                conn = app.state.apri()
            except Exception:  # noqa: BLE001, S112  (app bloccata: si riprova al giro dopo)
                continue
            try:
                cartella = cartella_del_telefono(conn)
                if telefono.chiave(conn) is not None and impronta_dei_file(cartella) != app.state.telefono["letto"]:
                    sincronizza_telefono(conn)
            except Exception:  # noqa: BLE001, S110
                pass
            finally:
                conn.close()

    def avvia_giro_del_telefono() -> None:
        if not app.state.telefono["giro"]:
            app.state.telefono["giro"] = True
            threading.Thread(target=giro_del_telefono, name="telefono", daemon=True).start()

    def aggiorna_dalle_banche(conn: sqlcipher.Connection, motivo: str) -> dict[str, Any]:
        adesso = datetime.now().isoformat(timespec="seconds")
        try:
            risultato = collegamento.aggiorna(conn, banca(), adesso)
        except enable_banking.ErroreBanca as errore:
            notturno.registra(conn, adesso, "errore", 0, str(errore))
            raise
        notturno.registra(conn, adesso, "ok", risultato["nuovi"], motivo)
        return risultato

    def scollega_dopo_ripristino() -> None:
        segno_file = dati / SCOLLEGA_TELEFONO
        if not segno_file.exists():
            return
        conn = app.state.apri()
        try:
            cartella = cartella_del_telefono(conn)
            telefono.scollega(conn)
            (cartella / telefono.FILE_PC).unlink(missing_ok=True)
        finally:
            conn.close()
        segno_file.unlink(missing_ok=True)

    def dopo_lo_sblocco() -> None:
        """Importa i movimenti scaricati di notte nella cassetta, crea i report mancanti, prepara la notte dopo."""
        conn = apri_vero()
        try:
            notturno.svuota_cassetta(conn, dati, date.today(), cartella_report or _cartella_report())
        except Exception as errore:  # noqa: BLE001
            # lo sblocco riesce comunque (la password era giusta): il problema resta nel registro degli aggiornamenti
            notturno.registra(conn, datetime.now().isoformat(timespec="seconds"), "errore", 0, type(errore).__name__)
        try:
            adesso = datetime.now()
            if backup.serve_un_backup(backup.cartella_backup(), adesso):
                backup.crea_backup(conn, app.state.chiave, dati, backup.cartella_backup(), adesso)
        except backup.ErroreBackup as errore:
            notturno.registra(conn, datetime.now().isoformat(timespec="seconds"), "errore", 0, f"backup: {errore}")
        try:
            scollega_dopo_ripristino()
            sincronizza_telefono(conn)  # le modifiche fatte sul telefono mentre il PC era chiuso, poi la copia nuova
        finally:
            conn.close()
        avvia_giro_del_telefono()

    def esito_cassaforte(azione: Callable[[], Any]) -> Any:
        try:
            return azione()
        except cassaforte.PasswordErrata as errore:
            raise HTTPException(401, "Password non corretta.") from errore
        except cassaforte.TroppiTentativi as errore:
            raise HTTPException(429, str(errore)) from errore
        except ValueError as errore:
            raise HTTPException(422, str(errore)) from errore
        except FileNotFoundError as errore:
            raise HTTPException(409, "La password non è ancora stata impostata.") from errore
    # Blocca le richieste con un Host diverso (difesa dal DNS rebinding da pagine web malevole).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def blocca_csrf(richiesta: Request, prossimo):  # type: ignore[no-untyped-def]
        percorso = richiesta.url.path
        if percorso.startswith("/api/") and percorso not in _SENZA_SESSIONE and not hmac.compare_digest(
            richiesta.cookies.get(COOKIE_SESSIONE, "").encode(), token_sessione(app).encode()
        ):
            rifiuto = JSONResponse({"detail": "Sessione non valida: chiudi e riapri Portafoglio dall'icona."}, status_code=401)
            for nome, valore in _SICUREZZA.items():
                rifiuto.headers.setdefault(nome, valore)
            return rifiuto
        # Una pagina web estranea può inviare moduli a 127.0.0.1 ma non può aggiungere questa intestazione
        # (servirebbe un permesso CORS che il motore non concede): così le modifiche arrivano solo dall'app.
        if richiesta.method not in ("GET", "HEAD", "OPTIONS") and richiesta.headers.get("x-portafoglio") != "1":
            return JSONResponse({"detail": "Richiesta non permessa."}, status_code=403)
        risposta = await prossimo(richiesta)
        # dopo ogni modifica riuscita fatta sul PC, la copia per il telefono si aggiorna
        if (richiesta.method not in ("GET", "HEAD", "OPTIONS") and risposta.status_code < 400
                and not percorso.startswith(("/api/telefono", "/api/sicurezza", "/api/sessione", "/api/backup/ripristina"))):
            await run_in_threadpool(copia_dopo_una_modifica)
        for nome, valore in _SICUREZZA.items():
            risposta.headers.setdefault(nome, valore)
        return risposta

    @app.exception_handler(ErroreApp)
    async def errore_dell_app(richiesta: Request, errore: ErroreApp) -> JSONResponse:
        codice = 404 if isinstance(errore, NonTrovato) else 409 if isinstance(errore, Conflitto) else 422
        risposta = JSONResponse({"detail": str(errore)}, status_code=codice)
        for nome, valore in _SICUREZZA.items():
            risposta.headers.setdefault(nome, valore)
        return risposta

    @app.get("/api/sessione")
    def sessione(t: Annotated[str, Query(max_length=128)] = "") -> Response:
        if not hmac.compare_digest(t.encode(), token_sessione(app).encode()):
            raise HTTPException(401, "Sessione non valida: chiudi e riapri Portafoglio dall'icona.")
        # il token esce dall'indirizzo: resta solo nel cookie, che le pagine non possono leggere (HttpOnly)
        risposta = RedirectResponse("/", status_code=303)
        risposta.set_cookie(COOKIE_SESSIONE, t, httponly=True, samesite="strict", path="/")
        return risposta

    @app.get("/api/salute")
    def salute(richiesta: Request) -> dict[str, str]:
        risposta = {"stato": "ok", "versione": __version__}
        nonce = richiesta.headers.get("x-prova")
        if nonce is not None:
            # l'avvio verifica di parlare con QUESTO motore e non con un programma che si è preso la porta
            if not re.fullmatch(r"[0-9a-fA-F]{32,128}", nonce):
                raise HTTPException(400, "Prova non valida.")
            risposta["prova"] = hmac.new(app.state.segreto, bytes.fromhex(nonce), hashlib.sha256).hexdigest()
        return risposta

    @app.get("/api/sicurezza")
    def sicurezza() -> dict[str, bool]:
        if sempre_aperta:
            return {"esiste": True, "con_password": False, "sbloccata": True, "sviluppo": True}
        return {**cassaforte.stato(file_chiavi), "sbloccata": app.state.chiave is not None, "sviluppo": False}

    @app.post("/api/sicurezza/crea", status_code=201)
    def crea_password(richiesta: Password) -> dict[str, str]:
        if sempre_aperta or file_chiavi.exists():
            raise HTTPException(409, "La password esiste già.")
        chiave, recupero = esito_cassaforte(lambda: cassaforte.crea(file_chiavi, richiesta.password))
        apri_database(file_db, chiave).close()  # crea subito il database cifrato con le tabelle
        app.state.chiave = chiave
        dopo_lo_sblocco()
        return {"chiave_recupero": recupero}

    @app.post("/api/sicurezza/sblocca")
    def sblocca(richiesta: Sblocco, dopo: BackgroundTasks) -> dict[str, str]:
        if not file_chiavi.exists():
            raise HTTPException(409, "La password non è ancora stata impostata.")
        if cassaforte.stato(file_chiavi)["con_password"]:
            password = richiesta.password or ""
            app.state.chiave = esito_cassaforte(lambda: cassaforte.apri_con_password(file_chiavi, password))
        else:
            app.state.chiave = esito_cassaforte(lambda: cassaforte.apri_senza_password(file_chiavi))
        dopo_lo_sblocco()
        dopo.add_task(email_in_sottofondo)  # le email (e il modello locale) possono metterci un po': dopo la risposta
        return {"stato": "sbloccata"}

    @app.post("/api/sicurezza/blocca")
    def blocca() -> dict[str, str]:
        app.state.chiave = None
        return {"stato": "bloccata"}

    @app.post("/api/sicurezza/cambia")
    def cambia_password(richiesta: CambioPassword) -> dict[str, str]:
        esito_cassaforte(lambda: cassaforte.cambia_password(file_chiavi, richiesta.vecchia, richiesta.nuova))
        return {"stato": "ok"}

    @app.post("/api/sicurezza/recupera")
    def recupera(richiesta: Recupero) -> dict[str, str]:
        chiave, nuovo = esito_cassaforte(lambda: cassaforte.apri_con_recupero(file_chiavi, richiesta.chiave_recupero, richiesta.nuova))
        app.state.chiave = chiave
        dopo_lo_sblocco()
        return {"chiave_recupero": nuovo}

    @app.post("/api/sicurezza/disattiva")
    def disattiva(richiesta: Password) -> dict[str, str]:
        esito_cassaforte(lambda: cassaforte.disattiva_password(file_chiavi, richiesta.password))
        return {"stato": "ok"}

    @app.post("/api/sicurezza/attiva")
    def attiva(richiesta: NuovaPassword) -> dict[str, str]:
        esito_cassaforte(lambda: cassaforte.attiva_password(file_chiavi, richiesta.nuova))
        return {"stato": "ok"}

    @app.get("/api/conti")
    def elenco_conti(conn: Db) -> list[dict[str, Any]]:
        return servizi.conti(conn, date.today())

    @app.patch("/api/conti/{conto}")
    def cambia_conto(conto: str, cambio: CambioConto, conn: Db) -> dict[str, str]:
        casi_conti.cambia_conto(conn, conto, cambio.nome, cambio.colore, cambio.risparmio)
        return {"stato": "ok"}

    @app.get("/api/riepilogo")
    def riepilogo(conn: Db, mese: str, conto: str | None = None) -> dict[str, Any]:
        anno, numero = _mese(mese)
        return servizi.riepilogo_mese(conn, anno, numero, conto or None)

    @app.get("/api/saldi")
    def saldi(conn: Db, mesi: Annotated[int, Query(ge=1, le=24)] = 6) -> list[dict[str, Any]]:
        return servizi.saldi_mensili(conn, date.today(), mesi)

    @app.get("/api/movimenti")
    def elenco_movimenti(
        conn: Db,
        mese: str | None = None,
        conto: str | None = None,
        categoria: str | None = None,
        testo: str | None = None,
        settimana: date | None = None,
        anno: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    ) -> list[dict[str, Any]]:
        # mese (AAAA-MM) vince; con solo anno, tutto l'anno ("Tutti i mesi")
        anno_mese, numero = _mese(mese) if mese else (anno, None)
        elenco = servizi.movimenti(conn, anno_mese, numero, conto or None, categoria or None, testo or None, settimana)
        articoli = articoli_dei_movimenti(conn)
        for m in elenco:
            m["articoli"] = articoli.get(m["impronta"], [])
        return elenco

    @app.get("/api/anni")
    def anni(conn: Db) -> list[int]:
        return servizi.anni_con_movimenti(conn)

    @app.patch("/api/movimenti/{impronta}")
    def cambia_categoria(impronta: str, cambio: CambioCategoria, conn: Db) -> dict[str, Any]:
        return casi_movimenti.cambia_categoria_movimento(conn, impronta, cambio.categoria, cambio.crea_regola)

    @app.get("/api/regole")
    def elenco_regole(conn: Db) -> list[dict[str, Any]]:
        return regole_utente.elenco_regole(conn)

    @app.post("/api/regole", status_code=201)
    def aggiungi_regola(regola: NuovaRegola, conn: Db) -> dict[str, Any]:
        return regole_utente.aggiungi_regola(conn, regola.testo, regola.categoria)

    @app.delete("/api/regole/{id_regola}", status_code=204)
    def elimina_regola(id_regola: int, conn: Db) -> Response:
        regole_utente.elimina_regola(conn, id_regola)
        return Response(status_code=204)

    @app.get("/api/categorie")
    def elenco_categorie(conn: Db) -> list[dict[str, Any]]:
        return casi_categorie.elenco_categorie(conn)

    @app.post("/api/categorie", status_code=201)
    def aggiungi_categoria(nuova: NuovaCategoria, conn: Db) -> dict[str, Any]:
        return casi_categorie.crea_categoria(conn, nuova.nome, nuova.colore, nuova.parole)

    @app.patch("/api/categorie/{nome}")
    def cambia_colore(nome: str, cambio: CambioColore, conn: Db) -> dict[str, str]:
        casi_categorie.cambia_colore_categoria(conn, nome, cambio.colore)
        return {"stato": "ok"}

    @app.delete("/api/categorie/{nome}", status_code=204)
    def elimina_categoria(nome: str, conn: Db) -> Response:
        casi_categorie.elimina_categoria(conn, nome)
        return Response(status_code=204)

    @app.post("/api/importa")
    def importa(conn: Db, conto: Annotated[str, Form()], file: Annotated[UploadFile, File()]) -> dict[str, int]:
        if not conn.execute("SELECT 1 FROM conti WHERE id = ?", (conto,)).fetchone():
            raise HTTPException(404, "Conto inesistente.")
        dati = file.file.read(DIMENSIONE_MASSIMA_FILE + 1)
        if len(dati) > DIMENSIONE_MASSIMA_FILE:
            raise HTTPException(413, "File troppo grande (massimo 10 MB).")
        with tempfile.TemporaryDirectory() as temporanea:
            percorso = Path(temporanea) / "estratto"
            percorso.write_bytes(dati)
            try:
                risultato = importa_file(conn, percorso, conto)
            except FormatoNonRiconosciuto as errore:
                raise HTTPException(422, str(errore).replace("estratto: ", "")) from errore
        return vars(risultato)

    @app.get("/api/report")
    def report(conn: Db, lunedi: str | None = None) -> dict[str, Any]:
        try:
            giorno = date.fromisoformat(lunedi) if lunedi else lunedi_di(date.today())
            return report_settimana(conn, giorno)
        except ValueError as errore:
            raise HTTPException(422, "Scegli un lunedì nel formato AAAA-MM-GG.") from errore

    @app.get("/api/report/pdf")
    def pdf_report(conn: Db, lunedi: str) -> FileResponse:
        riga = conn.execute("SELECT percorso_pdf FROM report WHERE lunedi = ? AND percorso_pdf != ''", (lunedi,)).fetchone()
        base = (cartella_report or _cartella_report()).resolve()
        percorso = Path(riga[0]).resolve() if riga else None
        # si servono solo i PDF della cartella dei report: mai un altro file del PC
        if not percorso or not percorso.is_relative_to(base) or percorso.suffix != ".pdf" or not percorso.is_file():
            raise HTTPException(404, "Il PDF di questa settimana non c'è ancora.")
        return FileResponse(percorso, media_type="application/pdf", filename=percorso.name, content_disposition_type="inline")

    @app.get("/api/report/elenco")
    def elenco(conn: Db) -> list[dict[str, Any]]:
        return elenco_report(conn, date.today())

    @app.get("/api/aggiornamenti")
    def aggiornamenti(conn: Db) -> dict[str, Any]:
        ultimi = [
            {"inizio": i, "fine": f, "esito": e, "nuovi": n, "messaggio": m}
            for i, f, e, n, m in conn.execute(
                "SELECT inizio, fine, esito, nuovi, messaggio FROM aggiornamenti ORDER BY id DESC LIMIT 10"
            )
        ]
        attiva = leggi_pianificazione()
        pianificazione = attiva or {"giorno": 0, "ora": "03:00"}
        return {
            "ultimi": ultimi,
            "prossimo": prossimo_aggiornamento(datetime.now(), pianificazione["giorno"], pianificazione["ora"]).isoformat(timespec="seconds"),
            "pianificato": attiva is not None,
            "giorno": pianificazione["giorno"],
            "ora": pianificazione["ora"],
            "cartella_report": str(cartella_report or _cartella_report()),
        }

    @app.post("/api/aggiornamenti/pianifica")
    def pianifica(scelta: Pianificazione, conn: Db) -> dict[str, Any]:
        try:
            esegui_pianifica(GIORNI_INGLESI[scelta.giorno], scelta.ora)
        except (OSError, subprocess.SubprocessError, RuntimeError) as errore:
            raise HTTPException(502, "Non sono riuscito a cambiare l'operazione pianificata di Windows.") from errore
        return aggiornamenti(conn)

    @app.post("/api/aggiornamenti/ora")
    def aggiorna_ora(conn: Db) -> dict[str, Any]:
        try:
            risultato = aggiorna_dalle_banche(conn, "aggiornato a mano")
        except enable_banking.ErroreBanca as errore:
            raise HTTPException(502, f"{errore} Se il consenso è scaduto, ricollega la banca.") from errore
        email = leggi_email(conn)
        fatti = crea_report_mancanti(conn, date.today(), cartella_report or _cartella_report())
        return {"nuovi": risultato["nuovi"], "report": [d.isoformat() for d in fatti], "ordini": email["ordini"]}

    # --- telefono (fase A8) ---

    @app.get("/api/telefono")
    def stato_telefono(conn: Db) -> dict[str, Any]:
        return {"abbinato": telefono.chiave(conn) is not None, "cartella": str(cartella_del_telefono(conn)),
                "ultima_copia": app.state.telefono["ultima_copia"], "esito": app.state.telefono["esito"]}

    @app.post("/api/telefono/abbina")
    def abbina_telefono(conn: Db) -> dict[str, str]:
        codice = telefono.abbina(conn)
        with lucchetto_telefono:
            scrivi_copia_telefono(conn)
        avvia_giro_del_telefono()
        # il QR contiene solo il codice e lo disegna il PC (nessun servizio esterno)
        # svg completo (con xmlns): l'interfaccia lo mostra come <img src="data:...">, svg_inline lì non si vede
        qr = io.BytesIO()
        segno.make(codice, error="m").save(qr, kind="svg", xmldecl=False, nl=False, scale=6, dark="#0f172a", light="#ffffff")
        return {"codice": codice, "qr": qr.getvalue().decode()}

    @app.post("/api/telefono/sincronizza")
    def sincronizza_ora(conn: Db) -> dict[str, Any]:
        return sincronizza_telefono(conn)

    @app.delete("/api/telefono", status_code=204)
    def scollega_telefono(conn: Db) -> Response:
        cartella = cartella_del_telefono(conn)
        telefono.scollega(conn)
        with lucchetto_telefono:
            (cartella / telefono.FILE_PC).unlink(missing_ok=True)
        app.state.telefono["ultima_copia"] = None
        return Response(status_code=204)

    def stato_syncthing(s: Any) -> dict[str, Any]:
        return {"disponibile": True, "errore": "", "dispositivi": s.dispositivi(), "condivisa_con": s.condivisa_con()}

    @app.get("/api/telefono/syncthing")
    def leggi_syncthing(conn: Db) -> dict[str, Any]:
        try:
            return stato_syncthing(syncthing())
        except _syncthing.NonDisponibile as errore:
            return {"disponibile": False, "errore": str(errore), "dispositivi": [], "condivisa_con": None}

    @app.post("/api/telefono/syncthing")
    def condividi_con_syncthing(scelta: DispositiviSyncthing, conn: Db) -> dict[str, Any]:
        """Crea (o aggiorna) in Syncthing la cartella del telefono, condivisa con i dispositivi scelti."""
        try:
            s = syncthing()
            s.condividi(cartella_del_telefono(conn), scelta.dispositivi)
            return stato_syncthing(s)
        except _syncthing.NonDisponibile as errore:
            raise HTTPException(503, str(errore)) from errore
        except ValueError as errore:
            raise HTTPException(422, str(errore)) from errore

    @app.put("/api/telefono/cartella")
    def cambia_cartella_telefono(scelta: CartellaTelefono, conn: Db) -> dict[str, str]:
        cartella = Path(scelta.cartella)
        # niente cartelle di rete (\\server\... o //server/...): i dati restano sul PC, e solo provare a crearla
        # farebbe partire una connessione verso quel server con le credenziali di Windows (revisione 1/11)
        if scelta.cartella.replace("/", "\\").startswith("\\\\"):
            raise HTTPException(422, "La cartella deve essere su questo PC, non in rete.")
        if not cartella.is_absolute():
            raise HTTPException(422, "Scrivi il percorso completo della cartella (per esempio C:\\Users\\...).")
        try:
            cartella.mkdir(parents=True, exist_ok=True)
        except OSError as errore:
            raise HTTPException(422, "Non riesco a creare questa cartella.") from errore
        with conn:
            conn.execute("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES ('telefono_cartella', ?)", (str(cartella).encode("utf-8"),))
        return {"cartella": str(cartella)}

    @app.get("/api/backup")
    def stato_backup(conn: Db) -> dict[str, Any]:
        cartella = backup.cartella_backup()
        return {"cartella": str(cartella), "backup": backup.elenco_backup(cartella), "sviluppo": sempre_aperta}

    @app.post("/api/backup")
    def fai_backup(conn: Db) -> dict[str, str]:
        if sempre_aperta or app.state.chiave is None:
            raise HTTPException(409, "Il backup si fa sull'app vera (non sul database di prova).")
        try:
            file = backup.crea_backup(conn, app.state.chiave, dati, backup.cartella_backup(), datetime.now())
        except backup.ErroreBackup as errore:
            raise HTTPException(503, str(errore)) from errore
        return {"nome": file.name}

    @app.post("/api/backup/ripristina")
    def ripristina_backup(scelta: SceltaBackup, conn: Db) -> dict[str, str]:
        if sempre_aperta:
            raise HTTPException(409, "Il ripristino si fa sull'app vera (non sul database di prova).")
        cartella = backup.cartella_backup()
        # solo un backup dell'elenco: mai un percorso scelto da fuori
        if scelta.nome not in {b["nome"] for b in backup.elenco_backup(cartella)}:
            raise HTTPException(404, "Backup non trovato.")
        conn.close()
        try:
            esito = backup.ripristina(cartella / scelta.nome, dati, datetime.now(), chiave_attuale=app.state.chiave)
        except backup.ErroreBackup as errore:
            raise HTTPException(422, str(errore)) from errore
        except PermissionError as errore:
            # Windows: il database è aperto in quel momento (giro del telefono, email); niente è stato sostituito
            raise HTTPException(409, "Il database è in uso in questo momento: riprova tra un minuto.") from errore
        # il backup può contenere una chiave del telefono già revocata: dopo un ripristino il telefono va riabbinato
        # (revisione di sicurezza A8). Se l'app resta aperta si scollega subito, altrimenti al prossimo sblocco.
        (dati / SCOLLEGA_TELEFONO).write_text("dopo un ripristino", encoding="utf-8")
        if esito["chiavi"] == "del backup":
            app.state.chiave = None  # backup di un'altra installazione: si riapre con la password di quel backup
        else:
            scollega_dopo_ripristino()
        return {"stato": "ripristinato", "prima": str(esito["prima"]), "chiavi": esito["chiavi"]}

    @app.get("/api/esporta/mesi")
    def mesi_da_esportare(conn: Db) -> list[dict[str, str]]:
        return [{"mese": m, "nome": esportazioni.nome_mese(m)} for m in esportazioni.mesi_disponibili(conn)]

    @app.post("/api/esporta")
    def esporta(richiesta: Esportazione, conn: Db) -> dict[str, str]:
        parti: set[str] = {"movimenti"} if richiesta.formato == "csv" else {str(p) for p in richiesta.parti}  # CSV: solo movimenti
        if not richiesta.parti:
            raise HTTPException(422, "Scegli almeno una cosa da includere.")
        try:
            dati = esportazioni.raccogli(conn, richiesta.mesi, parti)
        except ValueError as errore:
            raise HTTPException(422, str(errore)) from errore
        mesi = [m["mese"] for m in dati["mesi"]]
        nome = f"Portafoglio {'_'.join(dict.fromkeys([mesi[0], mesi[-1]]))}.{richiesta.formato}"
        cartella = cartella_esportazioni or _cartella_esportazioni()
        cartella.mkdir(parents=True, exist_ok=True)
        scrittori = {"pdf": scrivi_pdf_esportazione, "xlsx": formati.scrivi_xlsx, "csv": formati.scrivi_csv, "ods": formati.scrivi_ods}
        scrittori[richiesta.formato](dati, cartella / nome)
        return {"nome": nome, "cartella": str(cartella)}

    @app.get("/api/esporta/file")
    def file_esportato(conn: Db, nome: str) -> FileResponse:
        base = (cartella_esportazioni or _cartella_esportazioni()).resolve()
        percorso = (base / nome).resolve()
        # solo un nome di file della cartella delle esportazioni, con un'estensione nota: mai altri file del PC
        if Path(nome).name != nome or percorso.parent != base or percorso.suffix not in _TIPI_ESPORTAZIONE or not percorso.is_file():
            raise HTTPException(404, "File non trovato tra le esportazioni.")
        return FileResponse(percorso, media_type=_TIPI_ESPORTAZIONE[percorso.suffix], filename=percorso.name,
                            content_disposition_type="inline" if percorso.suffix == ".pdf" else "attachment")

    @app.get("/api/email")
    def caselle(conn: Db) -> list[dict[str, Any]]:
        # mai la password: solo quello che serve alla schermata
        return [
            {"id": i, "indirizzo": indirizzo, "server": server, "porta": porta, "ultima_lettura": ultima, "esito": esito, "ordini": n}
            for i, indirizzo, server, porta, ultima, esito, n in conn.execute(
                "SELECT c.id, c.indirizzo, c.server, c.porta, c.ultima_lettura, c.esito,"
                " (SELECT count(*) FROM ordini o WHERE o.casella = c.indirizzo) FROM caselle_email c ORDER BY c.id"
            )
        ]

    @app.post("/api/email", status_code=201)
    def aggiungi_casella(nuova: NuovaCasella, conn: Db) -> dict[str, int]:
        indirizzo = nuova.indirizzo.strip()
        if conn.execute("SELECT 1 FROM caselle_email WHERE indirizzo = ?", (indirizzo,)).fetchone():
            raise HTTPException(409, "Questa casella c'è già.")
        server, porta = (nuova.server, nuova.porta) if nuova.server else (posta_ordini.server_per(indirizzo) or (None, 0))
        if not server:
            raise HTTPException(422, "Non conosco il server di questa casella: scrivi il server IMAP (es. imap.dominio.it).")
        try:
            posta_ordini.prova_casella(server, porta, indirizzo, nuova.password, imap=imap)
        except posta_ordini.ErroreEmail as errore:
            raise HTTPException(400, str(errore)) from errore
        return {"id": posta_ordini.aggiungi_casella(conn, indirizzo, nuova.password, server, porta)}

    @app.delete("/api/email/{id_casella}", status_code=204)
    def togli_casella(id_casella: int, conn: Db) -> Response:
        with conn:
            conn.execute("DELETE FROM caselle_email WHERE id = ?", (id_casella,))  # gli ordini già letti restano
        return Response(status_code=204)

    @app.post("/api/email/leggi")
    def leggi_ora(conn: Db) -> dict[str, Any]:
        return leggi_email(conn)

    @app.get("/api/banca/stato")
    def stato_banca(conn: Db) -> dict[str, Any]:
        return {"pronta": banca().pronta(), "sandbox": enable_banking.in_sandbox(), "collegamenti": collegamento.collegamenti(conn)}

    @app.get("/api/banca/banche")
    def banche(conn: Db, paese: Annotated[str, Query(pattern=r"^[A-Z]{2}$")]) -> list[str]:
        return esito_banca(lambda: banca().banche(paese))

    @app.post("/api/banca/collega")
    def collega(richiesta: NuovoCollegamento, conn: Db) -> dict[str, str]:
        adesso = time.time()
        for vecchio in [s for s, (_, _, scade) in attese.items() if scade < adesso]:
            del attese[vecchio]
        stato = secrets.token_urlsafe(24)
        valido_fino = (datetime.now(UTC) + DURATA_CONSENSO).isoformat(timespec="seconds")
        url = esito_banca(lambda: banca().avvia(richiesta.banca, richiesta.paese, stato, valido_fino))
        attese[stato] = (richiesta.banca, richiesta.paese, adesso + DURATA_ATTESA)
        return {"url": url}

    @app.post("/api/banca/completa")
    def completa(richiesta: Ritorno, conn: Db) -> dict[str, Any]:
        indirizzo = richiesta.indirizzo.strip()
        if not indirizzo.startswith(enable_banking.INDIRIZZO_RITORNO + "?"):
            raise HTTPException(400, "Incolla l'indirizzo completo della pagina dopo l'autorizzazione (inizia con https://localhost:8443/).")
        parametri = urllib.parse.parse_qs(urllib.parse.urlsplit(indirizzo).query)
        stato = (parametri.get("state") or [""])[0]
        attesa = attese.pop(stato, None)
        if not attesa or attesa[2] < time.time():
            raise HTTPException(400, "Questo indirizzo non corrisponde a un collegamento aperto ora (o è scaduto): riprova da \"Apri la banca\".")
        if "error" in parametri:
            raise HTTPException(400, "La banca ha rifiutato il collegamento: nessun dato è stato letto.")
        codice = (parametri.get("code") or [""])[0]
        if not codice:
            raise HTTPException(400, "Nell'indirizzo manca il codice dell'autorizzazione.")
        nome, paese, _ = attesa
        cliente = banca()
        sessione = esito_banca(lambda: cliente.crea_sessione(codice))
        adesso = datetime.now().isoformat(timespec="seconds")
        conti = collegamento.salva_sessione(conn, sessione, nome, paese, adesso)
        risultato = esito_banca(lambda: collegamento.aggiorna(conn, cliente, adesso))
        return {"conti": conti, "nuovi": risultato["nuovi"], "doppioni": risultato["doppioni"], "storico": risultato["storico"]}

    @app.post("/api/banca/aggiorna")
    def aggiorna_banche(conn: Db) -> dict[str, Any]:
        adesso = datetime.now().isoformat(timespec="seconds")
        return esito_banca(lambda: collegamento.aggiorna(conn, banca(), adesso))

    @app.delete("/api/banca/collegamenti/{sessione}", status_code=204)
    def scollega(sessione: str, conn: Db) -> Response:
        if not any(c["id"] == sessione for c in collegamento.collegamenti(conn)):
            raise HTTPException(404, "Collegamento inesistente.")
        try:
            banca().chiudi_sessione(sessione)  # revoca il consenso; se la banca non risponde, scolleghiamo comunque
        except enable_banking.ErroreBanca:
            pass
        collegamento.scollega(conn, sessione)
        return Response(status_code=204)

    # Dopo tutte le API: il resto è l'interfaccia (StaticFiles non serve file fuori dalla cartella).
    interfaccia = cartella_interfaccia or Path(os.environ.get("PORTAFOGLIO_INTERFACCIA") or INTERFACCIA)
    if (interfaccia / "index.html").is_file():
        app.mount("/", StaticFiles(directory=interfaccia, html=True), name="interfaccia")

    return app


def token_sessione(app: FastAPI) -> str:
    """Il token di questo avvio: ricavato dal segreto del motore, che cambia a ogni avvio ed è già in motore.json."""
    return hmac.new(app.state.segreto, b"sessione", hashlib.sha256).hexdigest()


def scrivi_identita(app: FastAPI, cartella: Path) -> None:
    """Il segreto di questo motore, nella cartella dati dell'utente: solo l'app sa provare di essere il motore vero."""
    scrivi_atomico(cartella / "motore.json", json.dumps({"segreto": app.state.segreto.hex(), "porta": PORTA, "pid": os.getpid()}).encode("utf-8"))


def avvia() -> None:
    import uvicorn

    app = crea_app()
    scrivi_identita(app, cartella_dati())
    # access_log spento: gli indirizzi delle richieste contengono le parole cercate (dati personali)
    uvicorn.run(app, host=INDIRIZZO, port=PORTA, access_log=False)


if __name__ == "__main__":
    avvia()
