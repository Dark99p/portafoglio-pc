"""Lettura delle email d'ordine via IMAP, sul PC: sola lettura, senza segnare le email come lette.

Si cercano solo le email con parole d'ordine nell'oggetto, dall'ultima lettura; si salvano solo i dati dell'ordine.
"""

import email
import hashlib
import imaplib
import re
import ssl
from collections.abc import Callable
from datetime import date, timedelta
from email import policy
from email.message import Message
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.acquisti import abbina_ordini, salva_ordine
from portafoglio.modello import estrai_con_modello
from portafoglio.ordini import OrdineGrezzo, _data_email, da_schema, estrai_testo

PAROLE = ("ordine", "order", "conferma", "acquisto", "ricevuta", "receipt")
MASSIMO_EMAIL = 200
MASSIMA_DIMENSIONE = 5 * 1024 * 1024  # un'email d'ordine pesa molto meno: quelle enormi si saltano
_MESI_IMAP = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_SERVER = {
    ("gmail.com", "googlemail.com"): ("imap.gmail.com", 993),
    ("outlook.com", "outlook.it", "hotmail.com", "hotmail.it", "live.com", "live.it", "msn.com"): ("outlook.office365.com", 993),
    ("libero.it", "inwind.it", "blu.it", "iol.it"): ("imapmail.libero.it", 993),
    ("icloud.com", "me.com", "mac.com"): ("imap.mail.me.com", 993),
    ("yahoo.com", "yahoo.it"): ("imap.mail.yahoo.com", 993),
    ("virgilio.it", "tim.it", "alice.it"): ("in.virgilio.it", 993),
}

Imap = Callable[..., Any]
Modello = Callable[..., OrdineGrezzo | None]  # (testo, data_email, mittente=...)


class ErroreEmail(Exception):
    """La casella non risponde o rifiuta l'accesso."""


def imap_sicuro(server: str, porta: int, timeout: float = 30) -> imaplib.IMAP4_SSL:
    """IMAP su TLS con il certificato del server VERIFICATO (senza contesto, imaplib non lo verifica)."""
    return imaplib.IMAP4_SSL(server, porta, ssl_context=ssl.create_default_context(), timeout=timeout)


def server_per(indirizzo: str) -> tuple[str, int] | None:
    dominio = indirizzo.rsplit("@", 1)[-1].strip().casefold()
    for domini, server in _SERVER.items():
        if dominio in domini:
            return server
    return None


def _data_imap(giorno: date) -> str:
    return f"{giorno.day:02d}-{_MESI_IMAP[giorno.month - 1]}-{giorno.year}"


def _apri(server: str, porta: int, utente: str, password: str, imap: Imap) -> Any:
    try:
        casella = imap(server, porta, timeout=30)
    except OSError as errore:
        raise ErroreEmail(f"Il server {server} non risponde: controlla il nome del server e la connessione.") from errore
    try:
        casella.login(utente, password)
    except imaplib.IMAP4.error as errore:
        _chiudi(casella)
        raise ErroreEmail("Accesso non riuscito: controlla l'indirizzo e la password per le app.") from errore
    return casella


def _chiudi(casella: Any) -> None:
    try:
        casella.logout()
    except (OSError, imaplib.IMAP4.error):
        pass


def prova_casella(server: str, porta: int, utente: str, password: str, imap: Imap = imap_sicuro) -> None:
    """Prova l'accesso prima di salvare la casella (ErroreEmail se non va)."""
    _chiudi(_apri(server, porta, utente, password, imap))


def _dimensione_accettabile(casella: Any, numero: int) -> bool:
    """Chiede al server la dimensione prima di scaricare (review 26/10, punto 4): niente email enormi in memoria."""
    stato, dati = casella.fetch(str(numero), "(RFC822.SIZE)")
    risposta = b" ".join(p if isinstance(p, bytes) else b" ".join(x for x in p if isinstance(x, bytes)) for p in dati or [])
    trovata = re.search(rb"RFC822\.SIZE (\d+)", risposta)
    return stato == "OK" and trovata is not None and int(trovata.group(1)) <= MASSIMA_DIMENSIONE


def leggi_casella(server: str, porta: int, utente: str, password: str, dal: date,
                  imap: Imap = imap_sicuro) -> list[tuple[str, Message]]:
    """Le email d'ordine arrivate dal giorno `dal`: (Message-ID, messaggio). Al massimo 200, le più recenti."""
    casella = _apri(server, porta, utente, password, imap)
    try:
        casella.select("INBOX", readonly=True)
        numeri: set[int] = set()
        for parola in PAROLE:
            stato, dati = casella.search(None, "SINCE", _data_imap(dal), "SUBJECT", f'"{parola}"')
            if stato == "OK" and dati and dati[0]:
                numeri.update(int(n) for n in dati[0].split() if n.isdigit())
        messaggi = []
        for numero in sorted(numeri)[-MASSIMO_EMAIL:]:
            if not _dimensione_accettabile(casella, numero):
                continue  # troppo grande o dimensione sconosciuta: non si scarica nemmeno
            stato, dati = casella.fetch(str(numero), "(BODY.PEEK[])")
            grezzo = next((p[1] for p in dati or [] if isinstance(p, tuple) and len(p) > 1), None)
            if stato != "OK" or not isinstance(grezzo, bytes) or len(grezzo) > MASSIMA_DIMENSIONE:
                continue
            messaggio = email.message_from_bytes(grezzo, policy=policy.default)
            try:
                identita = str(messaggio["Message-ID"] or "") or hashlib.sha256(grezzo).hexdigest()
            except Exception:  # noqa: BLE001  (intestazione ostile: il parser di email può fallire con errori vari)
                identita = hashlib.sha256(grezzo).hexdigest()
            messaggi.append((identita, messaggio))
        return messaggi
    except (OSError, imaplib.IMAP4.error) as errore:
        raise ErroreEmail("La casella ha interrotto la lettura: riprova più tardi.") from errore
    finally:
        _chiudi(casella)


def aggiungi_casella(conn: sqlcipher.Connection, indirizzo: str, password: str, server: str, porta: int,
                     utente: str | None = None) -> int:
    with conn:
        cursore = conn.execute(
            "INSERT INTO caselle_email (indirizzo, server, porta, utente, password) VALUES (?, ?, ?, ?, ?)",
            (indirizzo.strip(), server.strip(), porta, (utente or indirizzo).strip(), password.encode()),
        )
    return int(cursore.lastrowid or 0)


def _gia_visto(conn: sqlcipher.Connection, identita: str) -> bool:
    chiave = hashlib.sha256(identita.strip().encode()).hexdigest()
    return conn.execute("SELECT 1 FROM ordini WHERE id = ?", (chiave,)).fetchone() is not None


def _ordine_da(messaggio: Message, modello: Modello) -> tuple[OrdineGrezzo | None, str]:
    """Prima i dati schema.org dell'email, poi il modello locale; il contenuto dell'email non è fidato."""
    ordine = da_schema(messaggio)
    if ordine is not None:
        return ordine, "schema"
    testo, data_email = estrai_testo(messaggio), _data_email(messaggio)
    mittente = str(messaggio["From"] or "")
    return (modello(testo, data_email, mittente=mittente) if testo and data_email else None), "modello"


def leggi_tutte(conn: sqlcipher.Connection, oggi: date, imap: Imap = imap_sicuro,
                modello: Modello = estrai_con_modello) -> dict[str, Any]:
    """Legge tutte le caselle: ordini nuovi (schema.org, poi modello locale), abbinamento ai movimenti.

    Una casella che non risponde non ferma le altre: l'errore resta nella casella e nel risultato.
    """
    esito: dict[str, Any] = {"caselle": 0, "ordini": 0, "abbinati": 0, "errori": []}
    caselle = conn.execute("SELECT id, indirizzo, server, porta, utente, password, ultima_lettura FROM caselle_email").fetchall()
    for id_, indirizzo, server, porta, utente, password, ultima in caselle:
        dal = date.fromisoformat(ultima) - timedelta(days=2) if ultima else date(oggi.year, 1, 1)
        try:
            messaggi = leggi_casella(server, porta, utente, bytes(password).decode(), dal, imap=imap)
        except ErroreEmail as errore:
            breve = "accesso non riuscito" if "Accesso" in str(errore) else "la casella non risponde"
            esito["errori"].append(f"{indirizzo}: {breve}")
            with conn:
                conn.execute("UPDATE caselle_email SET esito = ? WHERE id = ?", (f"errore: {errore}", id_))
            continue
        for identita, messaggio in messaggi:
            if _gia_visto(conn, identita):
                continue
            try:
                ordine, origine = _ordine_da(messaggio, modello)
            except Exception:  # noqa: BLE001, S112  (revisione 1/11: un'email rotta si salta, non blocca le altre per sempre)
                continue
            if ordine and salva_ordine(conn, identita, indirizzo, ordine, origine):
                esito["ordini"] += 1
        with conn:
            conn.execute("UPDATE caselle_email SET ultima_lettura = ?, esito = 'ok' WHERE id = ?", (oggi.isoformat(), id_))
        esito["caselle"] += 1
    esito["abbinati"] = abbina_ordini(conn)
    return esito
