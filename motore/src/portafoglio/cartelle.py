"""Dove vivono i dati: fuori dalla cartella del progetto."""

import os
from pathlib import Path


def cartella_dati() -> Path:
    """%LOCALAPPDATA%\\Portafoglio, oppure PORTAFOGLIO_DATI se impostata (test e prove)."""
    scelta = os.environ.get("PORTAFOGLIO_DATI")
    if scelta:
        percorso = Path(scelta)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        percorso = Path(base) / "Portafoglio"
    percorso.mkdir(parents=True, exist_ok=True)
    return percorso


def cartella_report() -> Path:
    r"""Documenti\Portafoglio\Report: i PDF del lunedì, dove Leonardo li trova (PORTAFOGLIO_REPORT per test e prove)."""
    scelta = os.environ.get("PORTAFOGLIO_REPORT")
    if scelta:
        return Path(scelta)
    casa = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(casa) / "Documents" / "Portafoglio" / "Report"


def cartella_esportazioni() -> Path:
    r"""Documenti\Portafoglio\Esportazioni (PORTAFOGLIO_ESPORTAZIONI per test e prove)."""
    scelta = os.environ.get("PORTAFOGLIO_ESPORTAZIONI")
    if scelta:
        return Path(scelta)
    casa = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(casa) / "Documents" / "Portafoglio" / "Esportazioni"


def cartella_telefono() -> Path:
    r"""Documenti\Portafoglio\Telefono: i due file per l'app Android (PORTAFOGLIO_TELEFONO per test e prove).

    Si può scegliere un'altra cartella in Impostazioni (quella di Syncthing, nella fase A9).
    """
    scelta = os.environ.get("PORTAFOGLIO_TELEFONO")
    if scelta:
        return Path(scelta)
    casa = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(casa) / "Documents" / "Portafoglio" / "Telefono"


def programma_di_windows(*nome: str) -> str:
    """Dal suo percorso fisso in System32: un programma con lo stesso nome nel PATH o nella cartella corrente non viene usato."""
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", *nome)


POWERSHELL = ("WindowsPowerShell", "v1.0", "powershell.exe")
