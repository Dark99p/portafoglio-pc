"""Syncthing sul PC (app Android, fase A9): Portafoglio crea e condivide la cartella «Portafoglio-telefono».

Parla solo con il Syncthing di questo PC (127.0.0.1), con la chiave API letta dal suo config.xml: niente Internet. La
cartella è quella dove il PC scrive la copia per il telefono; Syncthing la porta ai dispositivi scelti da Leonardo
(telefono e tablet), dove Syncthing-Fork la accetta (o da solo, con «accetta automaticamente»).
"""

import json
import os
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as DefusedET

ID_CARTELLA = "portafoglio-telefono"
NOME_CARTELLA = "Portafoglio-telefono"
_LOCALI = ("127.0.0.1", "localhost", "[::1]")

Trasporto = Callable[[str, str, Any], Any]


class NonDisponibile(Exception):
    """Syncthing non è installato, non è acceso o non risponde su questo PC."""


class NonTrovata(Exception):
    """La cartella non esiste in Syncthing."""


def config_predefinito() -> Path:
    scelta = os.environ.get("PORTAFOGLIO_SYNCTHING_CONFIG")
    if scelta:
        return Path(scelta)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Syncthing" / "config.xml"


def leggi_accesso(config: Path) -> tuple[str, str]:
    """Indirizzo e chiave API dal config.xml. La chiave non va mai fuori da questo PC: solo indirizzi locali."""
    try:
        testo = config.read_text(encoding="utf-8")
        # niente DTD né entità (il config di Syncthing non ne ha): ci pensa defusedxml, già usato da pianificazione.py
        radice = DefusedET.fromstring(testo, forbid_dtd=True)
    except DefusedXmlException as errore:
        raise NonDisponibile("La configurazione di Syncthing non è nel formato atteso.") from errore
    except (OSError, ET.ParseError, UnicodeDecodeError) as errore:
        raise NonDisponibile("Non trovo la configurazione di Syncthing su questo PC.") from errore
    gui = radice.find("gui")
    indirizzo = (gui.findtext("address") or "").strip() if gui is not None else ""
    chiave = (gui.findtext("apikey") or "").strip() if gui is not None else ""
    host = indirizzo.rsplit(":", 1)[0]
    if not chiave or host not in _LOCALI:
        raise NonDisponibile("Syncthing non è raggiungibile solo da questo PC: condividi la cartella a mano.")
    protocollo = "https" if gui is not None and gui.get("tls") == "true" else "http"
    return f"{protocollo}://{indirizzo}", chiave


def contesto_tls(config: Path) -> ssl.SSLContext:
    """Per l'https di Syncthing: si fida solo del suo certificato (https-cert.pem accanto al config), nient'altro.

    Il nome nel certificato è «syncthing», non l'indirizzo: per questo non si controlla il nome, ma la catena sì.
    """
    certificato = config.parent / "https-cert.pem"
    if not certificato.is_file():
        raise NonDisponibile("Non trovo il certificato di Syncthing accanto alla sua configurazione.")
    contesto = ssl.create_default_context(cafile=str(certificato))
    contesto.check_hostname = False
    return contesto


class _SenzaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any, **__: Any) -> None:  # la chiave non segue i rimandi verso altri indirizzi
        return None


def apri_diretto(contesto: ssl.SSLContext | None) -> urllib.request.OpenerDirector:
    """Chiamate dirette a 127.0.0.1: niente proxy di sistema (avrebbe la chiave API) e niente rimandi."""
    gestori: list[Any] = [urllib.request.ProxyHandler({}), _SenzaRedirect()]
    if contesto is not None:
        gestori.append(urllib.request.HTTPSHandler(context=contesto))
    return urllib.request.build_opener(*gestori)


def trasporto_http(base: str, chiave: str, contesto: ssl.SSLContext | None = None) -> Trasporto:
    apri = apri_diretto(contesto)

    def chiama(metodo: str, percorso: str, corpo: Any = None) -> Any:
        dati = json.dumps(corpo).encode() if corpo is not None else None
        richiesta = urllib.request.Request(base + percorso, data=dati, method=metodo,
                                           headers={"X-API-Key": chiave, "Content-Type": "application/json"})
        try:
            with apri.open(richiesta, timeout=5) as risposta:
                testo = risposta.read()
        except urllib.error.HTTPError as errore:
            if errore.code == 404:
                raise NonTrovata from errore
            raise NonDisponibile(f"Syncthing ha risposto con un errore ({errore.code}).") from errore
        except (urllib.error.URLError, OSError) as errore:
            raise NonDisponibile("Syncthing non risponde: è acceso su questo PC?") from errore
        return json.loads(testo) if testo else None

    return chiama


def collegato(config: Path | None = None) -> "Syncthing":
    percorso = config or config_predefinito()
    base, chiave = leggi_accesso(percorso)
    return Syncthing(trasporto_http(base, chiave, contesto_tls(percorso) if base.startswith("https://") else None))


class Syncthing:
    def __init__(self, trasporto: Trasporto):
        self._chiama = trasporto

    def _questo_pc(self) -> str:
        return self._chiama("GET", "/rest/system/status", None)["myID"]

    def dispositivi(self) -> list[dict[str, str]]:
        """I dispositivi conosciuti da Syncthing, tranne questo PC."""
        io = self._questo_pc()
        return [{"id": d["deviceID"], "nome": d.get("name") or d["deviceID"][:7]}
                for d in self._chiama("GET", "/rest/config/devices", None) if d["deviceID"] != io]

    def condivisa_con(self) -> list[str] | None:
        """Con quali dispositivi è condivisa la cartella; None se non c'è."""
        try:
            cartella = self._chiama("GET", f"/rest/config/folders/{ID_CARTELLA}", None)
        except NonTrovata:
            return None
        io = self._questo_pc()
        return [d["deviceID"] for d in cartella.get("devices", []) if d["deviceID"] != io]

    def condividi(self, percorso: Path, dispositivi: list[str]) -> None:
        """Crea (o aggiorna) la cartella in Syncthing: questo PC più i dispositivi scelti, invia e ricevi."""
        conosciuti = {d["id"] for d in self.dispositivi()}
        if not set(dispositivi) <= conosciuti:
            raise ValueError("Dispositivo sconosciuto a Syncthing.")
        percorso.mkdir(parents=True, exist_ok=True)
        # i file temporanei (la copia scritta a metà) non devono viaggiare
        # Syncthing rende .stignore nascosto e Windows non lascia riaprire un file nascosto con "w": si riscrive con r+
        stignore = percorso / ".stignore"
        with stignore.open("r+" if stignore.exists() else "w", encoding="utf-8") as f:
            f.write("(?d).*.tmp\n")
            f.truncate()
        cartella = self._chiama("GET", "/rest/config/defaults/folder", None) or {}
        cartella.update({
            "id": ID_CARTELLA, "label": NOME_CARTELLA, "path": str(percorso), "type": "sendreceive",
            "devices": [{"deviceID": i} for i in [self._questo_pc(), *dispositivi]],
        })
        self._chiama("PUT", f"/rest/config/folders/{ID_CARTELLA}", cartella)
