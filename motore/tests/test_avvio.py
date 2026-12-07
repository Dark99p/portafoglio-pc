from pathlib import Path

from portafoglio import avvio


def test_trova_il_primo_browser_installato(tmp_path):
    chrome = tmp_path / "chrome.exe"
    chrome.write_text("x")
    registro = {("HKLM", "chrome.exe"): str(chrome), ("HKCU", "msedge.exe"): str(tmp_path / "non-esiste.exe")}
    assert avvio.trova_browser(lambda radice, nome: registro.get((radice, nome))) == chrome
    assert avvio.trova_browser(lambda radice, nome: None) is None


def test_comando_della_finestra_in_modalita_app(tmp_path):
    comando = avvio.comando_finestra(Path("C:/chrome.exe"), "http://127.0.0.1:8765/", tmp_path / "finestra")
    assert comando[0] == str(Path("C:/chrome.exe"))
    assert "--app=http://127.0.0.1:8765/" in comando and f"--user-data-dir={tmp_path / 'finestra'}" in comando
    assert "--no-first-run" in comando


class Finti:
    def __init__(self, gia_acceso: bool) -> None:
        self.acceso = gia_acceso
        self.eventi: list[str] = []

    def motore_acceso(self) -> bool:
        return self.acceso

    def accendi(self):
        self.eventi.append("accendi")
        self.acceso = True
        return lambda: self.eventi.append("spegni")

    def finestra(self) -> None:
        self.eventi.append("finestra aperta e chiusa")


def test_se_il_motore_e_spento_lo_accende_e_poi_lo_spegne():
    f = Finti(gia_acceso=False)
    assert avvio.esegui(f.motore_acceso, f.accendi, f.finestra, attesa=0) == 0
    assert f.eventi == ["accendi", "finestra aperta e chiusa", "spegni"]


def test_se_il_motore_e_gia_acceso_apre_solo_la_finestra():
    f = Finti(gia_acceso=True)
    assert avvio.esegui(f.motore_acceso, f.accendi, f.finestra, attesa=0) == 0
    assert f.eventi == ["finestra aperta e chiusa"]  # non spegne un motore che non ha acceso lui


def test_se_il_motore_non_parte_si_ferma_con_un_errore():
    errori = []
    esito = avvio.esegui(lambda: False, lambda: (lambda: None), lambda: errori.append("finestra"), attesa=0.01,
                         avvisa=errori.append)
    assert esito == 1 and errori and "finestra" not in errori and "non è partito" in errori[0]


def test_icona(tmp_path):
    from PIL import Image

    from portafoglio.icona import crea_icona

    percorso = crea_icona(tmp_path / "portafoglio.ico")
    with Image.open(percorso) as ico:
        assert ico.format == "ICO" and (256, 256) in ico.info["sizes"] and (16, 16) in ico.info["sizes"]


def test_riconosce_il_motore_solo_dalla_firma(monkeypatch, tmp_path):
    import hashlib
    import hmac
    import io
    import json

    segreto = "11" * 32
    (tmp_path / "motore.json").write_text(json.dumps({"segreto": segreto, "porta": 8765}), encoding="utf-8")

    def motore_vero(richiesta, timeout=1):
        nonce = bytes.fromhex(richiesta.get_header("X-prova"))
        prova = hmac.new(bytes.fromhex(segreto), nonce, hashlib.sha256).hexdigest()
        return io.BytesIO(json.dumps({"stato": "ok", "versione": "0.1.0", "prova": prova}).encode())

    def impostore(richiesta, timeout=1):  # stessa forma della risposta, ma non conosce il segreto
        return io.BytesIO(json.dumps({"stato": "ok", "versione": "0.1.0", "prova": "00" * 32}).encode())

    monkeypatch.setattr(avvio.urllib.request, "urlopen", motore_vero)
    assert avvio.motore_acceso("http://127.0.0.1:8765/", tmp_path) is True
    monkeypatch.setattr(avvio.urllib.request, "urlopen", impostore)
    assert avvio.motore_acceso("http://127.0.0.1:8765/", tmp_path) is False
    assert avvio.porta_occupata_da_altri("http://127.0.0.1:8765/", tmp_path) is True
    (tmp_path / "motore.json").unlink()
    monkeypatch.setattr(avvio.urllib.request, "urlopen", motore_vero)  # anche il motore vero: senza il file non si fida
    assert avvio.motore_acceso("http://127.0.0.1:8765/", tmp_path) is False


def test_porta_occupata_da_un_altro_programma_nessuna_finestra():
    avvisi, finestre = [], []
    esito = avvio.esegui(lambda: False, lambda: (lambda: None), lambda: finestre.append(1), attesa=0.01,
                         avvisa=avvisi.append, occupata=lambda: True)
    assert esito == 1 and not finestre and "un altro programma" in avvisi[0]


def test_il_motore_parte_anche_senza_console(monkeypatch):
    """Con pythonw (l'icona) sys.stdout e sys.stderr sono None: uvicorn non deve cercare la console."""
    import sys

    import uvicorn

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    async def app_vuota(scope, ricevi, invia):  # basta un'app ASGI qualunque
        return None

    configurazione = uvicorn.Config(app_vuota, **avvio.OPZIONI_SERVER)
    configurazione.load()  # con le impostazioni predefinite di uvicorn: "Unable to configure formatter 'default'"
    assert configurazione.host == "127.0.0.1" and configurazione.access_log is False
