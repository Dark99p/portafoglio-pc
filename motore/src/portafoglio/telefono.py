"""Il telefono (app Android, fase A8): abbinamento, copia cifrata per il telefono, modifiche del telefono.

Tutto passa da una cartella (nella fase A9 quella di Syncthing) con due file, ognuno con un solo autore:
- dal-pc.portafoglio: la copia di tutto nel formato del telefono, scritta dal PC;
- dal-telefono.portafoglio: le modifiche fatte sul telefono, ognuna con un numero unico.
I file sono chiusi con AES-256-GCM e la chiave di sincronizzazione, che il PC crea con «Abbina un telefono» e tiene nel
database cifrato. Sul telefono arriva una volta sola, con il codice di abbinamento (QR o scritto a mano), mai dalla
cartella. Le modifiche del telefono si applicano in ordine di tempo (vince la più recente) e una volta sola.
"""

import base64
import hashlib
import json
import re
import secrets
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.casi_uso import categorie as casi_categorie
from portafoglio.casi_uso import conti as casi_conti
from portafoglio.casi_uso import movimenti as casi_movimenti
from portafoglio.casi_uso import regole_utente
from portafoglio.casi_uso.errori import ErroreApp
from portafoglio.scrittura import scrivi_atomico

FILE_PC = "dal-pc.portafoglio"
FILE_TELEFONO = "dal-telefono.portafoglio"  # fase A8 (un solo dispositivo); dalla A9 uno per dispositivo
MASSIMO_FILE = 20 * 1024 * 1024  # il file del telefono contiene solo modifiche: oltre è rovinato o malevolo
MASSIMO_MODIFICHE = 50_000
MASSIMO_DISPOSITIVI = 16  # file dei dispositivi letti a ogni giro (revisione di sicurezza A9)
MASSIMO_TOTALE = 64 * 1024 * 1024  # byte letti in tutto a ogni giro
_CHIAVE = "telefono_chiave"
_NUMERO = "telefono_numero"
_PREFISSO = "PF1"
_MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]


class CodiceSbagliato(ValueError):
    """Il codice di abbinamento non è valido (errore di battitura o codice incompleto)."""


class FileNonValido(ValueError):
    """Il file non si apre con questa chiave, è rovinato o non è del tipo atteso."""


# --- codice di abbinamento: PF1- + chiave in base32 + 4 lettere di controllo, a gruppi di 4 ---

def _controllo(chiave: bytes) -> str:
    return base64.b32encode(hashlib.sha256(b"portafoglio-abbinamento" + chiave).digest())[:4].decode()


def codice_abbinamento(chiave: bytes) -> str:
    corpo = base64.b32encode(chiave).decode().rstrip("=") + _controllo(chiave)
    return "-".join([_PREFISSO, *(corpo[i:i + 4] for i in range(0, len(corpo), 4))])


def chiave_da_codice(codice: str) -> bytes:
    pulito = "".join(codice.upper().split()).replace("-", "").replace("0", "O").replace("1", "I").replace("8", "B")
    pulito = pulito.removeprefix("PFI")  # «PF1» con l'1 diventato I qui sopra
    if len(pulito) != 56:
        raise CodiceSbagliato("Il codice non è completo.")
    corpo, controllo = pulito[:52], pulito[52:]
    try:
        chiave = base64.b32decode(corpo + "====")
    except ValueError as errore:
        raise CodiceSbagliato("Il codice contiene lettere non valide.") from errore
    if len(chiave) != 32 or _controllo(chiave) != controllo:
        raise CodiceSbagliato("Il codice non torna: controlla di averlo scritto bene.")
    return chiave


# --- abbinamento ---

def chiave(conn: sqlcipher.Connection) -> bytes | None:
    riga = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (_CHIAVE,)).fetchone()
    return bytes(riga[0]) if riga else None


def abbina(conn: sqlcipher.Connection) -> str:
    """Crea una chiave di sincronizzazione nuova (quella vecchia smette di valere) e rende il codice per il telefono."""
    nuova = secrets.token_bytes(32)
    with conn:
        conn.execute("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES (?, ?)", (_CHIAVE, nuova))
    return codice_abbinamento(nuova)


def scollega(conn: sqlcipher.Connection) -> None:
    with conn:
        conn.execute("DELETE FROM impostazioni WHERE chiave = ?", (_CHIAVE,))


# --- file cifrati ---

def chiudi(k: bytes, contenuto: Any, tipo: str) -> dict[str, Any]:
    nonce = secrets.token_bytes(12)
    cifrato = AESGCM(k).encrypt(nonce, json.dumps(contenuto, ensure_ascii=False).encode("utf-8"), tipo.encode())
    return {"versione": 1, "nonce": base64.b64encode(nonce).decode(), "cifrato": base64.b64encode(cifrato).decode()}


def apri(k: bytes, busta: Any, tipo: str) -> Any:
    try:
        if not isinstance(busta, dict) or busta.get("versione") != 1:
            raise FileNonValido("Formato del file sconosciuto.")
        aperto = AESGCM(k).decrypt(base64.b64decode(busta["nonce"], validate=True), base64.b64decode(busta["cifrato"], validate=True), tipo.encode())
        return json.loads(aperto.decode("utf-8"))
    except (InvalidTag, KeyError, ValueError, TypeError) as errore:
        if isinstance(errore, FileNonValido):
            raise
        raise FileNonValido("Il file non si apre con questa chiave.") from errore


# --- copia per il telefono (formato di src/porte/archivio.ts dell'app Android) ---

def _giorno(testo: str) -> str:
    d = date.fromisoformat(testo[:10])
    return f"{d.day} {_MESI[d.month - 1]} {d.year}"


def istantanea(conn: sqlcipher.Connection, oggi: date, adesso: datetime, copie: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    conti = []
    for i, banca, nome, tipo, colore, saldo, risparmio in conn.execute(
        "SELECT id, banca, nome, tipo, colore, saldo_iniziale_cent, risparmio FROM conti ORDER BY rowid"
    ):
        consenso = conn.execute(
            "SELECT max(s.valido_fino) FROM conti_banca b JOIN sessioni_banca s ON s.id = b.sessione WHERE b.conto = ?", (i,)
        ).fetchone()[0]
        conti.append({
            "id": i, "banca": banca, "nome": nome or banca, "tipo": tipo, "colore": colore, "saldoIniziale": saldo,
            "risparmio": bool(risparmio), "collegato": consenso is not None,
            "nota": f"Collegato · consenso fino al {_giorno(consenso)}" if consenso else "Aggiornato con i file",
        })
    movimenti = [
        {"impronta": imp, "conto": conto, "data": d, "descrizione": desc, "nota": nota, "importo": importo,
         "categoria": categoria, "categoriaManuale": bool(manuale)}
        for imp, conto, d, desc, nota, importo, categoria, manuale in conn.execute(
            "SELECT impronta, conto, data, descrizione, nota, importo_cent, categoria, categoria_manuale"
            " FROM movimenti ORDER BY data DESC, creato_il DESC, rowid DESC"
        )
    ]
    regole = [{"testo": t, "categoria": c, "origine": o} for t, c, o in conn.execute("SELECT testo, categoria, origine FROM regole ORDER BY id")]
    banche = conn.execute("SELECT fine FROM aggiornamenti WHERE esito = 'ok' ORDER BY id DESC LIMIT 1").fetchone()
    mese = oggi.isoformat()[:7]
    email = [
        {"casella": indirizzo, "ultimaLettura": f"{_giorno(ultima)} alle {ultima[11:16]}" if ultima else "mai",
         "ordiniDelMese": conn.execute("SELECT count(*) FROM ordini WHERE casella = ? AND substr(data, 1, 7) = ?", (indirizzo, mese)).fetchone()[0]}
        for indirizzo, ultima in conn.execute("SELECT indirizzo, ultima_lettura FROM caselle_email ORDER BY id")
    ]
    return {
        "dati": {"conti": conti, "movimenti": movimenti, "regole": regole, "categorie": casi_categorie.elenco_categorie(conn)},
        "oggi": oggi.isoformat(),
        "copiaDelPc": adesso.isoformat(timespec="minutes"),
        "bancheAggiornate": banche[0][:16] if banche else None,
        "report": [{"settimanaFinoAl": lunedi, "nota": "Report della settimana (PDF sul PC)"}
                   for (lunedi,) in conn.execute("SELECT lunedi FROM report ORDER BY lunedi DESC LIMIT 8")],
        "copieDiSicurezza": [{"quando": c["creato"], "peso": f"{c['dimensione'] / 1_000_000:.1f} MB".replace(".", ",")} for c in (copie or [])],
        "email": email,
        "applicate": [i for (i,) in conn.execute("SELECT id FROM telefono_applicate ORDER BY quando DESC LIMIT 5000")],
    }


def _numero_nuovo(conn: sqlcipher.Connection) -> int:
    """Il numero della copia: sale sempre (il telefono rifiuta una copia con un numero più basso di una già vista).

    È l'ora in millisecondi, ma mai meno dell'ultimo + 1: regge un orologio tornato indietro; dopo un ripristino da backup
    il numero salvato torna indietro, ma l'ora no.
    """
    riga = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (_NUMERO,)).fetchone()
    ultimo = int(bytes(riga[0]).decode()) if riga else 0
    numero = max(ultimo + 1, int(time.time() * 1000))
    with conn:
        conn.execute("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES (?, ?)", (_NUMERO, str(numero).encode()))
    return numero


def scrivi_copia(conn: sqlcipher.Connection, cartella: Path, oggi: date, adesso: datetime,
                 copie: list[dict[str, Any]] | None = None) -> Path | None:
    """Scrive dal-pc.portafoglio. Senza telefono abbinato non scrive niente."""
    k = chiave(conn)
    if k is None:
        return None
    cartella.mkdir(parents=True, exist_ok=True)
    file = cartella / FILE_PC
    contenuto = {**istantanea(conn, oggi, adesso, copie), "numero": _numero_nuovo(conn)}
    scrivi_atomico(file, json.dumps(chiudi(k, contenuto, "dal-pc")).encode("utf-8"))
    return file


# --- modifiche dal telefono (formato di src/casi-uso/modifiche.ts dell'app Android) ---

# Gli stessi limiti delle API del PC (web.py: NuovaCategoria, NuovaRegola, CambioConto, _COLORE): dal telefono non
# passa niente che il PC rifiuterebbe (revisione di sicurezza della fase A8).
_COLORE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _testo(minimo: int, massimo: int) -> Any:
    return lambda v: isinstance(v, str) and minimo <= len(v.strip()) and len(v) <= massimo


def _parole(v: Any) -> bool:
    return isinstance(v, list) and len(v) <= 50 and all(isinstance(p, str) and len(p) <= 80 for p in v)


_NOME = _testo(1, 40)
_ID = _testo(1, 200)
_SI_NO = lambda v: isinstance(v, bool)
_COLORE_OK = lambda v: isinstance(v, str) and bool(_COLORE.match(v))
_CAMPI: dict[str, dict[str, Any]] = {
    "categoriaMovimento": {"impronta": _ID, "categoria": lambda v: v is None or _NOME(v), "creaRegola": _SI_NO},
    "aggiungiRegola": {"testo": _testo(1, 80), "categoria": _NOME},
    "eliminaRegola": {"testo": _testo(1, 80), "categoria": _NOME},
    "creaCategoria": {"nome": _NOME, "colore": _COLORE_OK, "parole": _parole},
    "modificaCategoria": {"nome": _NOME, "nuovoNome": _NOME, "colore": _COLORE_OK},
    "eliminaCategoria": {"nome": _NOME},
    "conto": {"conto": _ID, "nome": _testo(0, 40), "colore": _COLORE_OK, "risparmio": _SI_NO},
    "aggiornamento": {},
    "leggiEmail": {},
}


def _valida(m: Any) -> str | None:
    """Il motivo per cui la modifica non è valida, oppure None."""
    if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not 0 < len(m["id"]) <= 100 or not isinstance(m.get("quando"), str):
        return "modifica senza numero o senza ora"
    tipo = m.get("tipo")
    campi = _CAMPI.get(tipo) if isinstance(tipo, str) else None
    if campi is None:
        return "tipo di modifica sconosciuto"
    for nome, valido in campi.items():
        if not valido(m.get(nome)):
            return f"campo «{nome}» non valido"
    return None


def _applica_una(conn: sqlcipher.Connection, m: dict[str, Any], richieste: set[str]) -> None:
    tipo = m["tipo"]
    if tipo == "categoriaMovimento":
        casi_movimenti.cambia_categoria_movimento(conn, m["impronta"], m["categoria"], m["creaRegola"])
    elif tipo == "aggiungiRegola":
        regole_utente.aggiungi_regola(conn, m["testo"], m["categoria"])
    elif tipo == "eliminaRegola":
        riga = conn.execute("SELECT id FROM regole WHERE testo = ? AND categoria = ? ORDER BY id LIMIT 1", (m["testo"], m["categoria"])).fetchone()
        if riga:
            regole_utente.elimina_regola(conn, riga[0])
    elif tipo == "creaCategoria":
        casi_categorie.crea_categoria(conn, m["nome"], m["colore"], m["parole"])
    elif tipo == "modificaCategoria":
        nome = casi_categorie.rinomina_categoria(conn, m["nome"], m["nuovoNome"]) if m["nuovoNome"] != m["nome"] else m["nome"]
        attuale = conn.execute("SELECT colore FROM categorie WHERE nome = ?", (nome,)).fetchone()
        if attuale and attuale[0].lower() != m["colore"].lower():
            casi_categorie.cambia_colore_categoria(conn, nome, m["colore"])
    elif tipo == "eliminaCategoria":
        casi_categorie.elimina_categoria(conn, m["nome"])
    elif tipo == "conto":
        casi_conti.cambia_conto(conn, m["conto"], m["nome"], m["colore"], m["risparmio"])
    else:  # aggiornamento, leggiEmail: le fa il PC, che ha le banche e le caselle
        richieste.add(tipo)


def file_telefono(nome: str) -> str:
    """Il file delle modifiche di un dispositivo (fase A9): ognuno il suo, così ogni file ha un solo autore."""
    if not re.fullmatch(r"[a-z0-9]{1,32}", nome):
        raise ValueError("Nome di dispositivo non valido.")
    return f"dal-telefono-{nome}.portafoglio"


def files_dei_telefoni(cartella: Path) -> list[Path]:
    """I file delle modifiche presenti: quello della fase A8 (un solo dispositivo) e quelli per dispositivo."""
    if not cartella.is_dir():
        return []
    trovati = [f for f in cartella.glob("dal-telefono-*.portafoglio") if re.fullmatch(r"dal-telefono-[a-z0-9]{1,32}\.portafoglio", f.name)]
    vecchio = cartella / FILE_TELEFONO
    return sorted(([vecchio] if vecchio.is_file() else []) + [f for f in trovati if f.is_file()])


def _leggi_modifiche(k: bytes, file: Path) -> list[Any] | str:
    """Le modifiche di un file, oppure il motivo per cui non si leggono (adesso: si riprova al giro dopo)."""
    try:
        if file.stat().st_size > MASSIMO_FILE:
            return "Il file del telefono è troppo grande: non lo apro."
        contenuto = apri(k, json.loads(file.read_text(encoding="utf-8")), "dal-telefono")
        modifiche = contenuto["modifiche"]
        if not isinstance(modifiche, list) or len(modifiche) > MASSIMO_MODIFICHE:
            raise FileNonValido("Elenco delle modifiche non valido.")
        return modifiche
    except FileNonValido:
        return "Il file del telefono non si apre con la chiave di adesso: riabbina il telefono (o aspetta che finisca di arrivare)."
    except (OSError, ValueError, KeyError, TypeError):
        return "Il file del telefono è rovinato o sta ancora arrivando: riprovo al prossimo giro."


_CONOSCIUTI = "telefono_dispositivi"


def _dispositivi_conosciuti(conn: sqlcipher.Connection) -> list[str]:
    riga = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (_CONOSCIUTI,)).fetchone()
    try:
        nomi = json.loads(bytes(riga[0]).decode()) if riga else []
    except ValueError:
        return []
    return [n for n in nomi if isinstance(n, str)] if isinstance(nomi, list) else []


def _ricorda_dispositivi(conn: sqlcipher.Connection, nomi: list[str]) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES (?, ?)", (_CONOSCIUTI, json.dumps(nomi[-64:]).encode()))


def applica_modifiche(conn: sqlcipher.Connection, cartella: Path) -> dict[str, Any]:
    """Legge i file delle modifiche dei dispositivi e applica quelle nuove, in ordine di tempo, una volta sola.

    Non lancia eccezioni per file mancanti, a metà o chiusi con un'altra chiave: lo dice in «errore» e si riprova dopo.
    Un file che non si legge non ferma quelli degli altri dispositivi.
    """
    esito: dict[str, Any] = {"applicate": 0, "saltate": [], "richieste": set(), "errore": ""}
    k = chiave(conn)
    if k is None:
        return esito
    modifiche: list[Any] = []
    errori: list[str] = []
    # Prima i dispositivi già riconosciuti (i loro file si sono già aperti con la chiave), poi gli altri, per nome: la data
    # dei file si può falsificare. Il tetto dei byte conta tutto quello che si legge, anche i file finti; al massimo
    # 16 dispositivi aperti e 4 volte tanti tentativi a giro (revisione di sicurezza A9).
    conosciuti = _dispositivi_conosciuti(conn)
    tutti = files_dei_telefoni(cartella)
    files = sorted(tutti, key=lambda f: (f.name not in conosciuti, f.name))
    if len(files) > MASSIMO_DISPOSITIVI * 4:
        errori.append(f"Nella cartella ci sono troppi file di dispositivi: ne leggo {MASSIMO_DISPOSITIVI * 4}.")
        files = files[: MASSIMO_DISPOSITIVI * 4]
    aperti = 0
    letti = 0
    nuovi: list[str] = []
    for file in files:
        if aperti >= MASSIMO_DISPOSITIVI:
            errori.append(f"Nella cartella ci sono troppi file di dispositivi: leggo solo i primi {MASSIMO_DISPOSITIVI}.")
            break
        try:
            peso = file.stat().st_size
        except OSError:
            continue
        if letti + peso > MASSIMO_TOTALE:
            errori.append("I file dei dispositivi sono troppo grandi in tutto: alcuni li salto.")
            continue
        letti += peso
        letto = _leggi_modifiche(k, file)
        if isinstance(letto, str):
            errori.append(letto)
        else:
            aperti += 1
            if file.name not in conosciuti:
                nuovi.append(file.name)
            modifiche.extend(letto)
            if len(modifiche) > MASSIMO_MODIFICHE:
                break
    if nuovi:
        _ricorda_dispositivi(conn, conosciuti + nuovi)
    esito["errore"] = " ".join(dict.fromkeys(errori))
    if len(modifiche) > MASSIMO_MODIFICHE:
        esito["errore"] = "Troppe modifiche dai telefoni: non le apro."
        return esito
    gia = {i for (i,) in conn.execute("SELECT id FROM telefono_applicate")}
    in_ordine = sorted(enumerate(modifiche), key=lambda coppia: (str(coppia[1].get("quando", "")) if isinstance(coppia[1], dict) else "", coppia[0]))
    for _, m in in_ordine:
        identificativo = m.get("id") if isinstance(m, dict) else None
        if isinstance(identificativo, str) and identificativo in gia:
            continue
        motivo = _valida(m)
        if motivo is None:
            try:
                _applica_una(conn, m, esito["richieste"])
            except ErroreApp as errore:
                motivo = str(errore)
            except Exception as errore:  # noqa: BLE001  (una modifica non deve mai bloccare quelle dopo, per sempre)
                motivo = f"errore inatteso ({type(errore).__name__})"
        if not isinstance(identificativo, str) or not 0 < len(identificativo) <= 100:
            esito["saltate"].append({"id": None, "motivo": motivo})
            continue
        with conn:
            conn.execute("INSERT OR IGNORE INTO telefono_applicate (id, quando, esito) VALUES (?, ?, ?)",
                         (identificativo, datetime.now().isoformat(timespec="seconds"), "applicata" if motivo is None else f"saltata: {motivo}"))
        gia.add(identificativo)
        if motivo is None:
            esito["applicate"] += 1
        else:
            esito["saltate"].append({"id": identificativo, "motivo": motivo})
    return esito
