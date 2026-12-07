import pytest
from aiuti import cliente
from test_posta_ordini import ImapFinto, casella_finta  # noqa: F401  (fixture: email inventate nel server finto)

from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo
from portafoglio.web import crea_app


@pytest.fixture
def client(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), imap=ImapFinto, modello_ordini=lambda t, d, mittente="": None)
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def test_aggiungi_leggi_togli_senza_mai_mostrare_la_password(client):
    assert client.get("/api/email").json() == []
    errata = client.post("/api/email", json={"indirizzo": "prova@esempio.example", "password": "sbagliata", "server": "imap.esempio"})
    assert errata.status_code == 400 and "password per le app" in errata.json()["detail"]
    senza_server = client.post("/api/email", json={"indirizzo": "prova@dominio-ignoto.example", "password": "x"})
    assert senza_server.status_code == 422 and "server" in senza_server.json()["detail"]
    fatta = client.post("/api/email", json={"indirizzo": "prova@esempio.example", "password": "app-password-finta", "server": "imap.esempio"})
    assert fatta.status_code == 201
    assert client.post("/api/email", json={"indirizzo": "prova@esempio.example", "password": "app-password-finta",
                                           "server": "imap.esempio"}).status_code == 409
    letta = client.post("/api/email/leggi").json()
    assert letta["ordini"] == 2 and letta["errori"] == []
    caselle = client.get("/api/email").json()
    assert caselle[0]["indirizzo"] == "prova@esempio.example" and caselle[0]["ordini"] == 2 and caselle[0]["esito"] == "ok"
    assert "password" not in str(caselle) and "app-password-finta" not in client.get("/api/email").text
    assert client.delete(f"/api/email/{caselle[0]['id']}").status_code == 204
    assert client.get("/api/email").json() == []


def test_server_proposto_per_gmail(client, monkeypatch):
    usati = []
    monkeypatch.setattr(ImapFinto, "__init__", lambda self, s, p, timeout=0: usati.append((s, p)) or setattr(self, "comandi", []))
    client.post("/api/email", json={"indirizzo": "utente.inventato@gmail.com", "password": "app-password-finta"})
    assert usati == [("imap.gmail.com", 993)]


def test_articoli_nei_movimenti_e_nel_report(client):
    movimenti = client.get("/api/movimenti", params={"mese": "2026-09"}).json()
    zalando = next(m for m in movimenti if m["descrizione"] == "Zalando")
    assert zalando["articoli"] == ["Felpa con cappuccio"]  # ordine di prova dei dati inventati
    assert all(isinstance(m["articoli"], list) for m in movimenti)
    report = client.get("/api/report", params={"lunedi": "2026-09-14"}).json()
    alta = next(s for s in report["piu_alte"] if s["descrizione"] == "Zalando")
    assert alta["articoli"] == ["Felpa con cappuccio"]


def test_csrf_sulle_caselle(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    grezzo = cliente(crea_app(lambda: apri_database(tmp_path / "s.db", "k")), base_url="http://127.0.0.1")
    assert grezzo.post("/api/email", json={"indirizzo": "a@b.example", "password": "x", "server": "s"}).status_code == 403
