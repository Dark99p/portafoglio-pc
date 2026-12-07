"""Test di caratterizzazione: fissano il comportamento pubblico dell'API PRIMA del refactoring di web.py.

Codici di stato, testi dei messaggi e forma delle risposte devono restare identici (piani/2026-10-26-refactoring-web.md).
"""

import pytest
from aiuti import cliente

from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo
from portafoglio.web import crea_app


@pytest.fixture
def client(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"))
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def _errore(risposta) -> tuple[int, str]:
    return risposta.status_code, risposta.json()["detail"]


# ---- categorie ----

def test_categorie_errori(client):
    nuova = {"nome": "  spesa   alimentare ", "colore": "#123456", "parole": []}
    assert _errore(client.post("/api/categorie", json=nuova)) == (409, 'Esiste già una categoria "spesa alimentare".')
    riservato = {"nome": "Viaggi", "colore": "#64748B", "parole": []}
    assert _errore(client.post("/api/categorie", json=riservato)) == (409, "Questo colore è già di un'altra categoria.")
    occupato = {"nome": "Viaggi", "colore": "#EB6834", "parole": []}
    assert _errore(client.post("/api/categorie", json=occupato)) == (409, "Questo colore è già di un'altra categoria.")
    assert _errore(client.patch("/api/categorie/Inesistente", json={"colore": "#123456"})) == (404, "Categoria inesistente.")
    assert _errore(client.patch("/api/categorie/Altro", json={"colore": "#64748b"})) == (409, "Questo colore è già di un'altra categoria.")
    assert _errore(client.patch("/api/categorie/Altro", json={"colore": "#eb6834"})) == (409, "Questo colore è già di un'altra categoria.")
    assert _errore(client.delete("/api/categorie/Altro")) == (409, "Le categorie di partenza non si possono eliminare.")
    assert client.post("/api/categorie", json={"nome": "X", "colore": "rosso", "parole": []}).status_code == 422


def test_categorie_successo(client):
    creata = client.post("/api/categorie", json={"nome": " Tabacchi  e giornali", "colore": "#ABCDEF", "parole": ["TABACCHI", "  "]})
    assert creata.status_code == 201
    corpo = creata.json()
    assert set(corpo) == {"nome", "spostati"} and corpo["nome"] == "Tabacchi e giornali" and isinstance(corpo["spostati"], int)
    assert corpo["spostati"] >= 1
    categorie = {c["nome"]: c for c in client.get("/api/categorie").json()}
    assert categorie["Tabacchi e giornali"] == {"nome": "Tabacchi e giornali", "colore": "#abcdef", "predefinita": False}
    regole = client.get("/api/regole").json()
    assert regole[0]["testo"] == "TABACCHI" and regole[0]["origine"] == "parola della categoria Tabacchi e giornali"
    assert client.patch("/api/categorie/Tabacchi e giornali", json={"colore": "#ABCDEE"}).json() == {"stato": "ok"}
    eliminata = client.delete("/api/categorie/Tabacchi e giornali")
    assert eliminata.status_code == 204 and eliminata.content == b""
    assert "Tabacchi e giornali" not in {c["nome"] for c in client.get("/api/categorie").json()}
    assert all(r["categoria"] != "Tabacchi e giornali" for r in client.get("/api/regole").json())


# ---- regole ----

def test_regole(client):
    assert _errore(client.post("/api/regole", json={"testo": "   ", "categoria": "Altro"})) == (422, "Scrivi il testo della regola.")
    assert _errore(client.post("/api/regole", json={"testo": "PIADINERIA", "categoria": "Boh"})) == (422, "Categoria inesistente.")
    fatta = client.post("/api/regole", json={"testo": "  PIADINERIA  ", "categoria": "Ristoranti e bar"})
    assert fatta.status_code == 201 and set(fatta.json()) == {"id", "applicata_a"} and fatta.json()["applicata_a"] >= 1
    elenco = client.get("/api/regole").json()
    assert set(elenco[-1]) == {"id", "testo", "categoria", "origine"}
    assert elenco[-1]["testo"] == "PIADINERIA" and elenco[-1]["origine"] == "creata da te"
    tolta = client.delete(f"/api/regole/{fatta.json()['id']}")
    assert tolta.status_code == 204 and tolta.content == b""
    assert client.delete("/api/regole/999999").status_code == 204  # cancellare una regola che non c'è non è un errore


# ---- movimenti ----

def test_movimenti(client):
    assert _errore(client.patch("/api/movimenti/inesistente", json={"categoria": "Altro"})) == (404, "Movimento inesistente.")
    tabacchi = next(m for m in client.get("/api/movimenti", params={"mese": "2026-10"}).json() if "TABACCHI" in m["descrizione"])
    assert _errore(client.patch(f"/api/movimenti/{tabacchi['impronta']}", json={"categoria": "Boh"})) == (422, "Categoria inesistente.")
    con_regola = client.patch(f"/api/movimenti/{tabacchi['impronta']}", json={"categoria": "Altro", "crea_regola": True}).json()
    assert con_regola["regola"] == "TABACCHI" and con_regola["aggiornati"] >= 2
    tolta = client.patch(f"/api/movimenti/{tabacchi['impronta']}", json={"categoria": None}).json()
    assert tolta == {"aggiornati": 1, "regola": None}
    dopo = next(m for m in client.get("/api/movimenti", params={"mese": "2026-10"}).json() if m["impronta"] == tabacchi["impronta"])
    assert dopo["categoria_manuale"] == 0


# ---- conti ----

def test_conti(client):
    assert _errore(client.patch("/api/conti/inesistente", json={"nome": "x"})) == (404, "Conto inesistente.")
    assert _errore(client.patch("/api/conti/uc", json={"colore": "#7c3aed"})) == (409, "Questo colore è già di un altro conto.")
    assert client.patch("/api/conti/uc", json={"nome": "  Principale  ", "colore": "#2563eb", "risparmio": False}).json() == {"stato": "ok"}
    conto = next(c for c in client.get("/api/conti").json() if c["id"] == "uc")
    assert (conto["nome"], conto["colore"], conto["risparmio"]) == ("Principale", "#2563eb", False)
