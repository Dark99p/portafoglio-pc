import sys

import pytest
from aiuti import cliente

from portafoglio import cassaforte
from portafoglio.web import crea_app

BUONA = "Casa#2026xyz"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)
    monkeypatch.setattr(cassaforte, "PARAMETRI_ARGON2", {"time_cost": 1, "memory_cost": 8, "parallelism": 1})
    return cliente(crea_app(cartella=tmp_path), base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def test_primo_avvio_e_sblocco(client, tmp_path):
    assert client.get("/api/sicurezza").json() == {"esiste": False, "con_password": False, "sbloccata": False, "sviluppo": False}
    assert client.get("/api/conti").status_code == 423
    debole = client.post("/api/sicurezza/crea", json={"password": "abcd1234"})
    assert debole.status_code == 422 and "Almeno un simbolo" in debole.json()["detail"]
    creata = client.post("/api/sicurezza/crea", json={"password": BUONA})
    assert creata.status_code == 201 and len(creata.json()["chiave_recupero"]) == 24
    assert client.post("/api/sicurezza/crea", json={"password": BUONA}).status_code == 409
    assert client.get("/api/conti").json() == []  # sbloccata subito dopo la creazione
    assert (tmp_path / "portafoglio.db").read_bytes()[:16] != b"SQLite format 3\x00"
    client.post("/api/sicurezza/blocca")
    assert client.get("/api/conti").status_code == 423
    errata = client.post("/api/sicurezza/sblocca", json={"password": "Sbagliata#1"})
    assert errata.status_code == 401 and errata.json()["detail"] == "Password non corretta."
    assert client.get("/api/conti").status_code == 423
    assert client.post("/api/sicurezza/sblocca", json={"password": BUONA}).status_code == 200
    assert client.get("/api/sicurezza").json() == {"esiste": True, "con_password": True, "sbloccata": True, "sviluppo": False}
    assert client.get("/api/conti").status_code == 200


def test_cambio_e_recupero(client):
    recupero = client.post("/api/sicurezza/crea", json={"password": BUONA}).json()["chiave_recupero"]
    assert client.post("/api/sicurezza/cambia", json={"vecchia": "Sbagliata#1", "nuova": "Mare-Blu-2026!"}).status_code == 401
    assert client.post("/api/sicurezza/cambia", json={"vecchia": BUONA, "nuova": "Mare-Blu-2026!"}).status_code == 200
    client.post("/api/sicurezza/blocca")
    nuovo = client.post("/api/sicurezza/recupera", json={"chiave_recupero": recupero, "nuova": "Terzo#Tentativo9"})
    assert nuovo.status_code == 200 and nuovo.json()["chiave_recupero"] != recupero
    assert client.get("/api/conti").status_code == 200
    client.post("/api/sicurezza/blocca")
    assert client.post("/api/sicurezza/sblocca", json={"password": "Mare-Blu-2026!"}).status_code == 401
    assert client.post("/api/sicurezza/sblocca", json={"password": "Terzo#Tentativo9"}).status_code == 200


def test_troppi_tentativi(client):
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    client.post("/api/sicurezza/blocca")
    for _ in range(5):
        client.post("/api/sicurezza/sblocca", json={"password": "Sbagliata#1"})
    attesa = client.post("/api/sicurezza/sblocca", json={"password": BUONA})
    assert attesa.status_code == 429 and "riprova tra" in attesa.json()["detail"]


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI esiste solo su Windows")
def test_disattiva_e_riattiva(client):
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    assert client.post("/api/sicurezza/disattiva", json={"password": "Sbagliata#1"}).status_code == 401
    assert client.post("/api/sicurezza/disattiva", json={"password": BUONA}).status_code == 200
    client.post("/api/sicurezza/blocca")
    assert client.post("/api/sicurezza/sblocca", json={}).status_code == 200  # niente password: apre Windows
    assert client.post("/api/sicurezza/attiva", json={"nuova": "Mare-Blu-2026!"}).status_code == 200
    client.post("/api/sicurezza/blocca")
    assert client.post("/api/sicurezza/sblocca", json={}).status_code == 401


def test_modifiche_alla_sicurezza_protette_da_csrf(tmp_path, monkeypatch):
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)
    grezzo = cliente(crea_app(cartella=tmp_path), base_url="http://127.0.0.1")
    assert grezzo.post("/api/sicurezza/crea", json={"password": BUONA}).status_code == 403


def test_allo_sblocco_si_svuota_la_cassetta_della_notte(client, tmp_path, monkeypatch):
    from portafoglio import notturno

    client.post("/api/sicurezza/crea", json={"password": BUONA})
    assert (tmp_path / "cassetta.pub").is_file() and (tmp_path / "collegamenti.json").is_file()
    client.post("/api/sicurezza/blocca")

    class Vuota:
        def saldo(self, uid):
            return None

        def movimenti(self, uid, dal, al):
            return []

    notturno.esegui(tmp_path, Vuota(), "2026-10-26T03:00:00", notifica=lambda t, x: None, cartella_report=tmp_path / "R")
    assert len(list((tmp_path / "posta").glob("*.bin"))) == 1
    assert client.post("/api/sicurezza/sblocca", json={"password": BUONA}).status_code == 200
    assert not list((tmp_path / "posta").glob("*.bin"))
