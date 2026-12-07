r"""Backup cifrato: database (copiato cifrato) e buste della chiave, in uno zip su D:\Backup Portafoglio.

Il backup si apre solo con la password o con la chiave di recupero, come l'app: chi trova il file non legge niente.
"""

import getpass
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.cartelle import POWERSHELL, programma_di_windows
from portafoglio.database import VERSIONE_SCHEMA, ChiaveErrata, apri_database, pragma_chiave
from portafoglio.scrittura import scrivi_atomico

DA_TENERE = 8
OGNI_QUANTI_GIORNI = 6
_NOMI = {"chiavi.json", "portafoglio.db", "info.json"}
_MASSIMO = 2 * 1024**3  # 2 GB: un database di spese resta molto più piccolo


class ErroreBackup(Exception):
    """Backup non riuscito, o file di backup non valido."""


def cartella_backup() -> Path:
    scelta = os.environ.get("PORTAFOGLIO_BACKUP")
    return Path(scelta) if scelta else Path("D:\\Backup Portafoglio")


def leggi_permessi(cartella: Path) -> tuple[str, str]:
    """(SID dell'utente, permessi della cartella in SDDL); stringhe vuote se non si leggono."""
    comando = ("$u = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
               "$s = (Get-Acl -LiteralPath $env:PORTAFOGLIO_CARTELLA).Sddl; Write-Output \"$u|$s\"")
    esito = subprocess.run(
        [programma_di_windows(*POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", comando],
        capture_output=True, text=True, check=False, env={**os.environ, "PORTAFOGLIO_CARTELLA": str(cartella.resolve())},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    utente, _, sddl = esito.stdout.strip().partition("|")
    return (utente, sddl) if esito.returncode == 0 else ("", "")


def permessi_del_contenuto(cartella: Path) -> list[str]:
    """I permessi (SDDL) di ogni file della cartella; ["?"] se non si leggono (e allora il controllo non passa)."""
    # ogni errore ferma il comando: un file di cui non si leggono i permessi non deve essere saltato in silenzio
    comando = ("$ErrorActionPreference = 'Stop'; Get-ChildItem -LiteralPath $env:PORTAFOGLIO_CARTELLA -Force | "
               "ForEach-Object { (Get-Acl -LiteralPath $_.FullName).Sddl }")
    esito = subprocess.run(
        [programma_di_windows(*POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", comando],
        capture_output=True, text=True, check=False, env={**os.environ, "PORTAFOGLIO_CARTELLA": str(cartella)},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    letti = esito.stdout.split()
    # e i permessi letti devono essere tanti quanti i file nella cartella
    return letti if esito.returncode == 0 and not esito.stderr.strip() and len(letti) == len(os.listdir(cartella)) else ["?"]


def permessi_sicuri(sddl: str, utente: str, cartella: bool = True) -> bool:
    """Proprietario l'utente (o Amministratori, Sistema), solo l'utente e Sistema ammessi.

    La cartella non deve ereditare permessi dal disco; i file dentro ereditano quelli (già controllati) della cartella.
    """
    proprietario = re.match(r"O:(.+?)(?=G:|D:|S:|$)", sddl)
    dacl = re.search(r"D:([A-Z]*)((?:\([^)]*\))*)", sddl)
    if not utente or proprietario is None or dacl is None or (cartella and "P" not in dacl.group(1)):
        return False
    if proprietario.group(1) not in {utente, "BA", "SY"}:
        return False
    voci = [voce.split(";") for voce in re.findall(r"\(([^)]*)\)", dacl.group(2))]
    return all(len(v) == 6 and (v[0] != "A" or v[5] in {utente, "SY"}) for v in voci)


def _e_un_collegamento(percorso: Path) -> bool:
    """Giunzione o collegamento simbolico: si potrebbe cambiare tra il controllo e la scrittura."""
    try:
        informazioni = os.lstat(percorso)
    except OSError:
        return False
    return bool(getattr(informazioni, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))         or stat.S_ISLNK(informazioni.st_mode)


def proteggi_cartella(cartella: Path) -> None:
    r"""Solo l'utente e il sistema nella cartella (review 26/10, punto 3).

    D:\ dà Modifica a tutti gli utenti autenticati e la cartella lo ereditava: un altro account del PC poteva copiare,
    cancellare o sostituire i backup. Su un disco senza permessi (FAT, exFAT) icacls fallisce e non c'è niente da fare.
    """
    if os.name != "nt":
        return
    utente = getpass.getuser()
    dominio = os.environ.get("USERDOMAIN")
    if dominio:
        utente = f"{dominio}\\{utente}"
    subprocess.run(
        [programma_di_windows("icacls.exe"), str(cartella.resolve()), "/inheritance:r", "/grant:r", f"{utente}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
        capture_output=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def crea_backup(conn: sqlcipher.Connection, chiave: str | bytes, cartella_dati: Path, destinazione: Path,
                adesso: datetime) -> Path:
    """Copia coerente (API di backup di SQLite) del database aperto, cifrata con la stessa chiave, più le buste."""
    try:
        destinazione.mkdir(parents=True, exist_ok=True)
        proteggi_cartella(destinazione)
    except OSError as errore:
        raise ErroreBackup(f"La cartella dei backup ({destinazione}) non è raggiungibile: il disco è collegato?") from errore
    if any(_e_un_collegamento(p) for p in (destinazione, *destinazione.parents)):
        raise ErroreBackup(f"La cartella dei backup ({destinazione}) passa per un collegamento a un'altra cartella: "
                           "backup fermato. Usa una cartella vera.")
    if os.name == "nt":
        utente, permessi = leggi_permessi(destinazione)
        if not permessi_sicuri(permessi, utente):
            # per esempio creata prima da un altro account, che ne resta proprietario: icacls non può toglierlo
            raise ErroreBackup(f"La cartella dei backup ({destinazione}) non è solo tua: un altro account del PC potrebbe "
                               "leggerla o cambiarla. Backup fermato: scegli un'altra cartella o sistemane i permessi.")
        if not all(permessi_sicuri(s, utente, cartella=False) for s in permessi_del_contenuto(destinazione)):
            raise ErroreBackup(f"Nella cartella dei backup ({destinazione}) ci sono file che non sono tuoi: "
                               "backup fermato. Controlla la cartella e togli i file che non riconosci.")
    nome = f"Portafoglio {adesso:%Y-%m-%d %H%M}.backup"
    with tempfile.TemporaryDirectory() as temporanea:
        copia = Path(temporanea) / "portafoglio.db"
        destinatario = sqlcipher.connect(str(copia))
        try:
            destinatario.execute(pragma_chiave(chiave))
            conn.backup(destinatario)
        finally:
            destinatario.close()
        if copia.read_bytes()[:16] == b"SQLite format 3\x00":
            raise ErroreBackup("La copia del database non risulta cifrata: backup annullato.")
        info = {"creato": adesso.isoformat(timespec="seconds"), "schema": VERSIONE_SCHEMA, "app": "Portafoglio"}
        # file nuovo con un nome casuale, creato in modo esclusivo: un file messo lì prima non viene mai riusato
        descrittore, provvisorio = tempfile.mkstemp(dir=destinazione, prefix=".Portafoglio-", suffix=".tmp")
        try:
            with os.fdopen(descrittore, "wb") as aperto, zipfile.ZipFile(aperto, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(copia, "portafoglio.db")
                chiavi = cartella_dati / "chiavi.json"
                if chiavi.is_file():
                    z.write(chiavi, "chiavi.json")
                else:
                    z.writestr("chiavi.json", "{}")  # sviluppo: la chiave non è in una busta
                z.writestr("info.json", json.dumps(info))
                z.close()
                aperto.flush()
                os.fsync(aperto.fileno())  # come scrittura.scrivi_atomico: i dati sul disco prima dello scambio
            os.replace(provvisorio, destinazione / nome)
        except BaseException:
            Path(provvisorio).unlink(missing_ok=True)
            raise
    for vecchio in elenco_backup(destinazione)[DA_TENERE:]:
        (destinazione / vecchio["nome"]).unlink(missing_ok=True)
    return destinazione / nome


def elenco_backup(destinazione: Path) -> list[dict[str, Any]]:
    """I backup presenti, dal più recente (il nome contiene data e ora)."""
    if not destinazione.is_dir():
        return []
    file = sorted(destinazione.glob("Portafoglio *.backup"), key=lambda p: p.name, reverse=True)
    return [{"nome": f.name, "creato": f.name[12:27], "dimensione": f.stat().st_size} for f in file]


def serve_un_backup(destinazione: Path, adesso: datetime) -> bool:
    elenco = elenco_backup(destinazione)
    if not elenco:
        return True
    try:
        ultimo = datetime.strptime(elenco[0]["creato"], "%Y-%m-%d %H%M")
    except ValueError:
        return True
    return adesso - ultimo > timedelta(days=OGNI_QUANTI_GIORNI)


def _leggi_backup(file: Path) -> dict[str, bytes]:
    try:
        with zipfile.ZipFile(file) as z:
            voci = z.infolist()
            nomi = {v.filename for v in voci}
            if nomi != _NOMI or any(v.file_size > _MASSIMO for v in voci):
                raise ErroreBackup("Questo file non è un backup di Portafoglio valido.")
            contenuto = {v.filename: z.read(v.filename) for v in voci}  # solo i 3 nomi attesi: niente percorsi
    except (zipfile.BadZipFile, OSError) as errore:
        raise ErroreBackup("Il file di backup è rovinato o non si apre.") from errore
    if contenuto["portafoglio.db"][:16] == b"SQLite format 3\x00" or len(contenuto["portafoglio.db"]) < 1024:
        raise ErroreBackup("Il database nel backup non è cifrato o è incompleto: non lo ripristino.")
    try:
        json.loads(contenuto["chiavi.json"])
    except ValueError as errore:
        raise ErroreBackup("Le chiavi nel backup sono rovinate.") from errore
    return contenuto


def _si_apre_con(contenuto_db: bytes, chiave: str | bytes | None) -> bool:
    if chiave is None:
        return False
    with tempfile.TemporaryDirectory() as temporanea:
        prova = Path(temporanea) / "prova.db"
        prova.write_bytes(contenuto_db)
        try:
            apri_database(prova, chiave).close()
        except (ChiaveErrata, sqlcipher.DatabaseError):
            return False
    return True


def ripristina(file: Path, cartella_dati: Path, adesso: datetime, chiave_attuale: str | bytes | None = None) -> dict[str, Any]:
    """Rimette il database del backup; i file attuali vanno in "prima del ripristino ...".

    Le chiavi di oggi restano se aprono il database del backup (stessa installazione: la chiave dei dati non cambia
    con la password). Così un ripristino non riporta mai in vita una vecchia password. Solo per un backup di un'altra
    installazione servono le sue chiavi, ma il conteggio dei tentativi sbagliati resta quello attuale.
    """
    contenuto = _leggi_backup(file)  # tutto controllato prima di toccare qualunque file
    stesse_chiavi = _si_apre_con(contenuto["portafoglio.db"], chiave_attuale)
    prima = cartella_dati / f"prima del ripristino {adesso:%Y-%m-%d %H%M}"
    prima.mkdir(parents=True, exist_ok=True)
    for nome in ("portafoglio.db", "chiavi.json"):
        attuale = cartella_dati / nome
        if attuale.exists():
            shutil.copy2(attuale, prima / nome)
    da_scrivere = {"portafoglio.db": contenuto["portafoglio.db"]}
    if not stesse_chiavi:
        chiavi = json.loads(contenuto["chiavi.json"])
        try:
            attuali = json.loads((cartella_dati / "chiavi.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            attuali = {}
        for campo in ("errori", "bloccato_fino"):
            chiavi[campo] = max(int(chiavi.get(campo, 0) or 0), int(attuali.get(campo, 0) or 0))
        da_scrivere["chiavi.json"] = json.dumps(chiavi).encode()
    for nome, dati in da_scrivere.items():
        scrivi_atomico(cartella_dati / nome, dati)
    return {"prima": prima, "chiavi": "attuali" if stesse_chiavi else "del backup"}
