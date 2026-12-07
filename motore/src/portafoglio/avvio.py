"""Apre Portafoglio come un programma: motore acceso (se serve) e finestra propria, senza barra degli indirizzi.

Lanciato dall'icona sul desktop con `pythonw -m portafoglio.avvio` (nessuna finestra nera). La finestra è il browser
in modalità app, con un profilo separato: niente cronologia, estensioni o accessi della navigazione normale.
Quando la finestra si chiude, il motore acceso da qui si spegne.
"""

import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from portafoglio.cartelle import cartella_dati

INDIRIZZO = "http://127.0.0.1:8765/"
# log_config=None: con pythonw (l'icona) non c'è una console, e la configurazione predefinita di uvicorn la cerca
OPZIONI_SERVER = {"host": "127.0.0.1", "port": 8765, "access_log": False, "log_level": "warning", "log_config": None}
_BROWSER = ("msedge.exe", "chrome.exe", "brave.exe")

LeggiRegistro = Callable[[str, str], str | None]


def _app_path(radice: str, nome: str) -> str | None:
    """Percorso di un programma registrato in App Paths (HKLM o HKCU)."""
    import winreg

    chiave_radice = winreg.HKEY_LOCAL_MACHINE if radice == "HKLM" else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(chiave_radice, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{nome}") as chiave:
            return str(winreg.QueryValue(chiave, None))
    except OSError:
        return None


def trova_browser(leggi: LeggiRegistro = _app_path) -> Path | None:
    for nome in _BROWSER:
        for radice in ("HKLM", "HKCU"):
            percorso = leggi(radice, nome)
            if percorso and Path(percorso).is_file():
                return Path(percorso)
    return None


def comando_finestra(browser: Path, indirizzo: str, profilo: Path) -> list[str]:
    return [
        str(browser), f"--app={indirizzo}", f"--user-data-dir={profilo}",
        "--no-first-run", "--no-default-browser-check", "--disable-sync", "--window-size=1400,900",
    ]


def motore_acceso(indirizzo: str = INDIRIZZO, cartella: Path | None = None) -> bool:
    """Risponde il NOSTRO motore? Deve firmare un numero casuale con il segreto scritto in motore.json.

    Un programma che si prende la porta 8765 può imitare la risposta, ma non conosce il segreto.
    """
    try:
        identita = json.loads(((cartella or cartella_dati()) / "motore.json").read_text(encoding="utf-8"))
        segreto = bytes.fromhex(identita["segreto"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    nonce = os.urandom(16)
    richiesta = urllib.request.Request(indirizzo + "api/salute", headers={"X-Prova": nonce.hex()})
    try:
        with urllib.request.urlopen(richiesta, timeout=1) as risposta:  # solo 127.0.0.1
            dati = json.loads(risposta.read(10_000))
    except (OSError, ValueError):
        return False
    atteso = hmac.new(segreto, nonce, hashlib.sha256).hexdigest()
    return isinstance(dati, dict) and hmac.compare_digest(str(dati.get("prova", "")), atteso)


def indirizzo_di_accesso(base: str = INDIRIZZO.rstrip("/"), cartella: Path | None = None) -> str:
    """L'indirizzo che apre la finestra: porta il token di sessione del motore acceso (vedi web.token_sessione).

    Il token si ricava dal segreto in motore.json, come fa il motore: così non serve scriverlo da nessuna parte.
    """
    identita = json.loads(((cartella or cartella_dati()) / "motore.json").read_text(encoding="utf-8"))
    token = hmac.new(bytes.fromhex(identita["segreto"]), b"sessione", hashlib.sha256).hexdigest()
    return f"{base}/api/sessione?t={token}"


def porta_occupata_da_altri(indirizzo: str = INDIRIZZO, cartella: Path | None = None) -> bool:
    """Qualcosa risponde sulla porta, ma non è il nostro motore."""
    try:
        with urllib.request.urlopen(indirizzo + "api/salute", timeout=1):
            pass
    except urllib.error.HTTPError:
        pass  # risponde, anche se con un errore: la porta è occupata
    except OSError:
        return False
    return not motore_acceso(indirizzo, cartella)


def esegui(acceso: Callable[[], bool], accendi: Callable[[], Callable[[], None]], finestra: Callable[[], None],
           attesa: float = 20, avvisa: Callable[[str], None] | None = None,
           occupata: Callable[[], bool] | None = None) -> int:
    """Accende il motore se serve, apre la finestra e aspetta che si chiuda; spegne solo il motore acceso qui."""
    spegni = None
    if not acceso():
        if occupata and occupata():
            (avvisa or _avvisa)("La porta 8765 è usata da un altro programma: per sicurezza Portafoglio non si apre "
                                "(potrebbe essere una pagina che imita l'app). Riavvia il PC e riprova.")
            return 1
        spegni = accendi()
        scadenza = time.monotonic() + attesa
        while not acceso():
            if time.monotonic() > scadenza:
                spegni()
                (avvisa or _avvisa)("Il motore di Portafoglio non è partito. Riprova; se succede ancora, guarda avvio.log.")
                return 1
            time.sleep(0.2)
    try:
        finestra()
    finally:
        if spegni:
            spegni()
    return 0


def _accendi_motore() -> Callable[[], None]:
    import uvicorn

    from portafoglio.web import crea_app, scrivi_identita

    app = crea_app()
    scrivi_identita(app, cartella_dati())
    server = uvicorn.Server(uvicorn.Config(app, **OPZIONI_SERVER))
    filo = threading.Thread(target=server.run, daemon=True)
    filo.start()

    def spegni() -> None:
        server.should_exit = True
        filo.join(timeout=10)

    return spegni


def _profilo_in_uso(profilo: Path) -> bool:
    """Il browser tiene aperto il file "lockfile" del profilo finché ha almeno una finestra."""
    blocco = profilo / "lockfile"
    if not blocco.exists():
        return False
    try:
        blocco.unlink()  # se si cancella, nessuno lo stava usando (il browser lo ricrea all'avvio)
    except PermissionError:
        return True
    except OSError:
        return False
    return False


def _apri_finestra(browser: Path | None, profilo: Path) -> None:
    if browser is None:
        os.startfile(indirizzo_di_accesso())  # nessun browser in modalità app: si apre nel browser predefinito
        _avvisa("Non ho trovato Chrome, Edge o Brave: Portafoglio si apre nel browser normale. Chiudi questo messaggio per spegnerlo.")
        return
    processo = subprocess.Popen(comando_finestra(browser, indirizzo_di_accesso(), profilo))
    processo.wait()
    # Se il profilo era già aperto, il browser passa la finestra al processo esistente ed esce subito:
    # il motore resta acceso finché il profilo è in uso.
    while _profilo_in_uso(profilo):
        time.sleep(5)


def _avvisa(messaggio: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, messaggio, "Portafoglio", 0x40)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        print(messaggio, file=sys.stderr)


def main() -> int:
    # pythonw: niente console, sys.stdout e sys.stderr sono None. Le scritte vanno a vuoto invece di far fallire l'avvio.
    for nome in ("stdout", "stderr"):
        if getattr(sys, nome) is None:
            setattr(sys, nome, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115  (resta aperto finché gira l'app)
    dati = cartella_dati()
    try:
        browser = trova_browser()
        profilo = dati / "finestra"
        return esegui(lambda: motore_acceso(INDIRIZZO, dati), _accendi_motore, lambda: _apri_finestra(browser, profilo),
                      occupata=lambda: porta_occupata_da_altri(INDIRIZZO, dati))
    except Exception as errore:  # noqa: BLE001  (con pythonw non c'è una console: l'errore va nel registro)
        with (dati / "avvio.log").open("a", encoding="utf-8") as registro:
            registro.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {type(errore).__name__}: {errore}\n")
        _avvisa("Portafoglio non è riuscito ad aprirsi. Il motivo è in avvio.log, nella cartella dei dati.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
