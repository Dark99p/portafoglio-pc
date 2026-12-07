import base64
import json
import os
import sys

import pytest

from portafoglio import cassaforte
from portafoglio.cassaforte import PasswordErrata, TroppiTentativi

BUONA = "Casa#2026xyz"
NUOVA = "Mare-Blu-2026!"


@pytest.fixture(autouse=True)
def argon_leggero(monkeypatch):
    # nei test Argon2 usa pochi KiB: i parametri veri (64 MiB) sono verificati a parte
    monkeypatch.setattr(cassaforte, "PARAMETRI_ARGON2", {"time_cost": 1, "memory_cost": 8, "parallelism": 1})


def test_parametri_veri_robusti():
    vero = cassaforte.PARAMETRI_PRODUZIONE
    assert vero["memory_cost"] >= 64 * 1024 and vero["time_cost"] >= 3


def test_giro_completo(tmp_path):
    f = tmp_path / "chiavi.json"
    chiave, recupero = cassaforte.crea(f, BUONA)
    assert len(chiave) == 32
    assert cassaforte.stato(f) == {"esiste": True, "con_password": True}
    assert cassaforte.apri_con_password(f, BUONA) == chiave
    cassaforte.cambia_password(f, BUONA, NUOVA)
    with pytest.raises(PasswordErrata):
        cassaforte.apri_con_password(f, BUONA)
    assert cassaforte.apri_con_password(f, NUOVA) == chiave
    stessa, nuovo_recupero = cassaforte.apri_con_recupero(f, recupero.lower().replace("-", " "), "Terzo#Tentativo9")
    assert stessa == chiave and nuovo_recupero != recupero
    with pytest.raises(PasswordErrata):
        cassaforte.apri_con_password(f, NUOVA)
    with pytest.raises(PasswordErrata):
        cassaforte.apri_con_recupero(f, recupero, "Quarto#Tentativo9")  # la vecchia chiave di recupero non vale più
    assert cassaforte.apri_con_password(f, "Terzo#Tentativo9") == chiave


def test_cambio_con_vecchia_sbagliata(tmp_path):
    f = tmp_path / "chiavi.json"
    cassaforte.crea(f, BUONA)
    with pytest.raises(PasswordErrata):
        cassaforte.cambia_password(f, "Sbagliata#1", NUOVA)
    assert len(cassaforte.apri_con_password(f, BUONA)) == 32


def test_troppi_tentativi(tmp_path):
    f = tmp_path / "chiavi.json"
    cassaforte.crea(f, BUONA)
    for _ in range(5):
        with pytest.raises(PasswordErrata):
            cassaforte.apri_con_password(f, "Sbagliata#1")
    with pytest.raises(TroppiTentativi) as attesa:
        cassaforte.apri_con_password(f, BUONA)
    assert attesa.value.secondi >= 1
    assert json.loads(f.read_text(encoding="utf-8"))["errori"] == 5  # il contatore resta anche dopo un riavvio


def test_azzerare_il_contatore_nel_file_non_toglie_l_attesa(tmp_path):
    """Review 26/10, punto 6: chi scrive in chiavi.json può azzerare errori e attesa; il motore acceso li ricorda."""
    f = tmp_path / "chiavi.json"
    cassaforte.crea(f, BUONA)
    for _ in range(6):
        with pytest.raises((PasswordErrata, TroppiTentativi)):
            cassaforte.apri_con_password(f, "Sbagliata#1")
    dati = json.loads(f.read_text(encoding="utf-8"))
    dati["errori"], dati["bloccato_fino"] = 0, 0
    f.write_text(json.dumps(dati), encoding="utf-8")
    with pytest.raises(TroppiTentativi):
        cassaforte.apri_con_password(f, BUONA)


def test_file_rubato_non_basta(tmp_path):
    f = tmp_path / "chiavi.json"
    chiave, recupero = cassaforte.crea(f, BUONA)
    testo = f.read_text(encoding="utf-8")
    for forma in (chiave.hex(), base64.b64encode(chiave).decode(), base64.urlsafe_b64encode(chiave).decode(), BUONA, recupero):
        assert forma not in testo
    assert chiave not in f.read_bytes()


def test_requisiti_password():
    assert cassaforte.controlla_password(BUONA) == []
    assert cassaforte.controlla_password("abcd1234efgh") == ["Almeno un simbolo"]
    assert set(cassaforte.controlla_password("abc")) == {"Almeno 12 caratteri", "Almeno un numero", "Almeno un simbolo"}
    with pytest.raises(ValueError):
        cassaforte.crea(__import__("pathlib").Path("non-usato.json"), "debole")


def test_scrittura_interrotta_lascia_il_file_vecchio(tmp_path, monkeypatch):
    f = tmp_path / "chiavi.json"
    cassaforte.crea(f, BUONA)
    prima = f.read_bytes()

    def guasto(*_):
        raise OSError("disco pieno")

    monkeypatch.setattr(os, "replace", guasto)
    with pytest.raises(OSError):
        cassaforte.cambia_password(f, BUONA, NUOVA)
    assert f.read_bytes() == prima


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI esiste solo su Windows")
def test_senza_password_con_windows(tmp_path):
    f = tmp_path / "chiavi.json"
    chiave, _ = cassaforte.crea(f, BUONA)
    with pytest.raises(PasswordErrata):
        cassaforte.disattiva_password(f, "Sbagliata#1")
    cassaforte.disattiva_password(f, BUONA)
    assert cassaforte.stato(f) == {"esiste": True, "con_password": False}
    assert cassaforte.apri_senza_password(f) == chiave
    cassaforte.attiva_password(f, NUOVA)
    assert cassaforte.stato(f)["con_password"] is True
    assert cassaforte.apri_con_password(f, NUOVA) == chiave


def test_tentativi_in_parallelo_non_aggirano_il_limite(tmp_path, monkeypatch):
    """Richieste contemporanee non devono superare i 5 errori prima dell'attesa (segnalazione security-guidance)."""
    import threading
    import time as orologio

    f = tmp_path / "chiavi.json"
    cassaforte.crea(f, BUONA)
    vera = cassaforte._kek

    def lenta(*argomenti, **opzioni):
        orologio.sleep(0.05)  # allarga la finestra in cui due richieste leggono lo stesso contatore
        return vera(*argomenti, **opzioni)

    monkeypatch.setattr(cassaforte, "_kek", lenta)
    errate, bloccate = [], []

    def prova():
        try:
            cassaforte.apri_con_password(f, "Sbagliata#1")
        except PasswordErrata:
            errate.append(1)
        except TroppiTentativi:
            bloccate.append(1)

    fili = [threading.Thread(target=prova) for _ in range(12)]
    for t in fili:
        t.start()
    for t in fili:
        t.join()
    assert len(errate) == 5 and len(bloccate) == 7


def test_almeno_12_caratteri():
    """Review 26/10, punto 5: 8 caratteri misti restano attaccabili offline se chiavi.json venisse rubato."""
    assert cassaforte.controlla_password("Casa#2026xy") == ["Almeno 12 caratteri"]  # 11
    assert cassaforte.controlla_password("Casa#2026xyz") == []  # 12


def test_una_password_corta_gia_impostata_apre_ancora(tmp_path, monkeypatch):
    """La regola vale per le password nuove: chi ne ha una di 8-11 caratteri non resta chiuso fuori."""
    f = tmp_path / "chiavi.json"
    with monkeypatch.context() as m:
        m.setattr(cassaforte, "controlla_password", lambda password: [])  # come con la regola di prima
        chiave, _ = cassaforte.crea(f, "Casa#26x")
    assert cassaforte.apri_con_password(f, "Casa#26x") == chiave
    with pytest.raises(ValueError, match="12 caratteri"):
        cassaforte.cambia_password(f, "Casa#26x", "Casa#27x")
