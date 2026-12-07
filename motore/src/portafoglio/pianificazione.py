"""Aggiornamento automatico: l'operazione pianificata di Windows (dettaglio del sistema, fuori dalle rotte HTTP).

Legge giorno e ora con `schtasks /XML` e li cambia con `pianifica.ps1`; calcola il prossimo aggiornamento.
"""

import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from portafoglio.cartelle import POWERSHELL, programma_di_windows

NOME_OPERAZIONE = "Portafoglio - aggiornamento del lunedi"


GIORNI_INGLESI = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PIANIFICA = Path(__file__).resolve().parents[3] / "pianifica.ps1"  # app/pianifica.ps1
_NS_OPERAZIONI = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
_SENZA_FINESTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def pianificazione_da_xml(testo: str) -> dict[str, Any] | None:
    """Giorno (0 = lunedì) e ora dall'XML dell'operazione pianificata di Windows."""
    from defusedxml import ElementTree

    try:
        radice = ElementTree.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", testo))
    except Exception:  # noqa: BLE001  (XML rovinato: come se l'operazione non ci fosse)
        return None
    inizio = radice.find(f".//{_NS_OPERAZIONI}StartBoundary")
    giorni = radice.find(f".//{_NS_OPERAZIONI}DaysOfWeek")
    if inizio is None or giorni is None or not inizio.text or len(giorni) == 0:
        return None
    nome = giorni[0].tag.replace(_NS_OPERAZIONI, "")
    if nome not in GIORNI_INGLESI or len(inizio.text) < 16:
        return None
    return {"giorno": GIORNI_INGLESI.index(nome), "ora": inizio.text[11:16]}


def leggi_pianificazione() -> dict[str, Any] | None:
    """Giorno e ora dell'aggiornamento automatico, o None se non è attivo."""
    try:
        esito = subprocess.run([programma_di_windows("schtasks.exe"), "/Query", "/TN", NOME_OPERAZIONE, "/XML"], capture_output=True, timeout=15,
                               check=False, creationflags=_SENZA_FINESTRA)
    except (OSError, subprocess.SubprocessError):
        return None
    return pianificazione_da_byte(esito.stdout) if esito.returncode == 0 else None


def pianificazione_da_byte(grezzo: bytes) -> dict[str, Any] | None:
    """schtasks dichiara UTF-16 ma di solito scrive byte normali: UTF-16 solo se c'è il BOM."""
    if grezzo.startswith((b"\xff\xfe", b"\xfe\xff")):
        testo = grezzo.decode("utf-16")
    else:
        try:
            testo = grezzo.decode("utf-8")
        except UnicodeDecodeError:
            testo = grezzo.decode("cp1252", errors="replace")
    # pianificazione_da_xml toglie la dichiarazione "UTF-16", che non corrisponde al testo già decodificato
    return pianificazione_da_xml(testo)


def operazione_pianificata() -> bool:
    return leggi_pianificazione() is not None


def esegui_pianifica(giorno: str, ora: str) -> None:
    """Crea o aggiorna l'operazione pianificata con pianifica.ps1 (valori già controllati, passati come argomenti)."""
    esito = subprocess.run(
        [programma_di_windows(*POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PIANIFICA),
         "-Giorno", giorno, "-Ora", ora],
        capture_output=True, timeout=60, check=False, creationflags=_SENZA_FINESTRA,
    )
    if esito.returncode != 0:
        raise RuntimeError("Windows non ha accettato la nuova pianificazione.")


def prossimo_aggiornamento(adesso: datetime, giorno: int, ora: str) -> datetime:
    ore, minuti = int(ora[:2]), int(ora[3:5])
    giorni = (giorno - adesso.weekday()) % 7
    prossimo = (adesso + timedelta(days=giorni)).replace(hour=ore, minute=minuti, second=0, microsecond=0)
    return prossimo if prossimo > adesso else prossimo + timedelta(days=7)


def _prossimo_lunedi(adesso: datetime) -> datetime:
    return prossimo_aggiornamento(adesso, 0, "03:00")
