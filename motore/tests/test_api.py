from pathlib import Path

import pytest
from aiuti import cliente

from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo
from portafoglio.web import crea_app

FILE = Path(__file__).parent / "file"


@pytest.fixture
def client(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    return cliente(
        crea_app(lambda: apri_database(tmp_path / "s.db", "k")), base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"}
    )


def test_conti(client):
    conti = client.get("/api/conti").json()
    assert [(c["id"], c["nome"], c["colore"]) for c in conti] == [("uc", "UniCredit", "#0d9488"), ("rv", "Revolut", "#7c3aed")]
    assert all(isinstance(c["saldo"], int) for c in conti)


def test_riepilogo(client):
    r = client.get("/api/riepilogo", params={"mese": "2026-10"}).json()
    assert r["mese"] == "2026-10" and r["uscite"] > 0 and len(r["per_settimana"]) == 5
    assert client.get("/api/riepilogo", params={"mese": "ottobre"}).status_code == 422
    vuoto = client.get("/api/riepilogo", params={"mese": "2026-11"}).json()
    assert vuoto["uscite"] == 0 and vuoto["per_categoria"] == []


def test_saldi(client):
    saldi = client.get("/api/saldi", params={"mesi": 3}).json()
    assert len(saldi) == 3 and saldi[-1]["mese"] >= "2026-10"


def test_movimenti_e_correzione_categoria(client):
    da_controllare = client.get("/api/movimenti", params={"mese": "2026-10", "categoria": "Da controllare"}).json()
    tabacchi = next(m for m in da_controllare if "TABACCHI" in m["descrizione"])
    risposta = client.patch(f"/api/movimenti/{tabacchi['impronta']}", json={"categoria": "Altro", "crea_regola": True})
    assert risposta.status_code == 200
    assert risposta.json()["regola"] == "TABACCHI"
    assert risposta.json()["aggiornati"] >= 1
    rimasti = client.get("/api/movimenti", params={"mese": "2026-10", "categoria": "Da controllare"}).json()
    assert not any("TABACCHI" in m["descrizione"] for m in rimasti)
    assert any(r["testo"] == "TABACCHI" and r["categoria"] == "Altro" for r in client.get("/api/regole").json())


def test_categoria_inesistente_rifiutata(client):
    m = client.get("/api/movimenti", params={"mese": "2026-10"}).json()[0]
    assert client.patch(f"/api/movimenti/{m['impronta']}", json={"categoria": "Inventata"}).status_code == 422
    assert client.patch("/api/movimenti/nessuno", json={"categoria": "Altro"}).status_code == 404


def test_scelta_manuale_non_sovrascritta(client):
    esselunga = next(
        m for m in client.get("/api/movimenti", params={"mese": "2026-10", "testo": "esselunga"}).json()
    )
    client.patch(f"/api/movimenti/{esselunga['impronta']}", json={"categoria": "Altro"})
    client.post("/api/regole", json={"testo": "Esselunga", "categoria": "Spesa alimentare"})
    with open(FILE / "unicredit.csv", "rb") as f:
        client.post("/api/importa", data={"conto": "uc"}, files={"file": ("u.csv", f, "text/csv")})
    dopo = client.get("/api/movimenti", params={"mese": "2026-10", "testo": "esselunga"}).json()
    assert next(m for m in dopo if m["impronta"] == esselunga["impronta"])["categoria"] == "Altro"


def test_regole_aggiungi_ed_elimina(client):
    nuova = client.post("/api/regole", json={"testo": "PIADINERIA", "categoria": "Ristoranti e bar"}).json()
    assert nuova["applicata_a"] >= 1
    assert client.delete(f"/api/regole/{nuova['id']}").status_code == 204
    assert all(r["id"] != nuova["id"] for r in client.get("/api/regole").json())
    assert client.post("/api/regole", json={"testo": " ", "categoria": "Altro"}).status_code == 422


def test_categorie_colori_unici(client):
    assert client.post("/api/categorie", json={"nome": "Abbigliamento", "colore": "#eb6834"}).status_code == 409
    assert client.post("/api/categorie", json={"nome": "Abbigliamento", "colore": "#64748B"}).status_code == 409  # di "Da controllare"
    creata = client.post("/api/categorie", json={"nome": "Abbigliamento", "colore": "#ff00aa", "parole": ["Zalando", "Vinted"]})
    assert creata.status_code == 201
    assert client.post("/api/categorie", json={"nome": "abbigliamento", "colore": "#123456"}).status_code == 409
    assert client.patch("/api/categorie/Abbigliamento", json={"colore": "#2a78d6"}).status_code == 409
    assert client.patch("/api/categorie/Abbigliamento", json={"colore": "#00aa88"}).status_code == 200
    vinted = client.get("/api/movimenti", params={"testo": "vinted"}).json()
    assert vinted and all(m["categoria"] == "Abbigliamento" for m in vinted)
    assert client.delete("/api/categorie/Spesa alimentare").status_code == 409
    assert client.delete("/api/categorie/Abbigliamento").status_code == 204
    assert all(m["categoria"] is None for m in client.get("/api/movimenti", params={"testo": "vinted"}).json())


def test_conti_rinomina_e_colore(client):
    assert client.patch("/api/conti/rv", json={"nome": "Revolut spese"}).status_code == 200
    assert client.patch("/api/conti/rv", json={"colore": "#0d9488"}).status_code == 409
    assert [c["nome"] for c in client.get("/api/conti").json()] == ["UniCredit", "Revolut spese"]
    assert client.patch("/api/conti/rv", json={"nome": ""}).status_code == 200
    assert client.get("/api/conti").json()[1]["nome"] == "Revolut"


def test_importa_file(client):
    with open(FILE / "revolut.csv", "rb") as f:
        r = client.post("/api/importa", data={"conto": "rv"}, files={"file": ("rv.csv", f, "text/csv")})
    assert r.status_code == 200 and r.json()["letti"] == 3
    brutto = client.post("/api/importa", data={"conto": "rv"}, files={"file": ("x.pdf", b"%PDF-1.7", "application/pdf")})
    assert brutto.status_code == 422 and "Revolut o UniCredit" in brutto.json()["detail"]
    assert client.post("/api/importa", data={"conto": "zz"}, files={"file": ("rv.csv", b"a", "text/csv")}).status_code == 404


def test_database_bloccato(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "giusta")
    client = cliente(crea_app(lambda: apri_database(tmp_path / "s.db", "sbagliata")), base_url="http://127.0.0.1")
    risposta = client.get("/api/conti")
    assert risposta.status_code == 503
    assert risposta.json()["detail"] == "Database bloccato"
    assert client.get("/api/salute").status_code == 200


def test_csrf_modifiche_senza_intestazione_rifiutate(tmp_path):
    """Una pagina web estranea può inviare moduli a 127.0.0.1, ma non può aggiungere X-Portafoglio."""
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    grezzo = cliente(crea_app(lambda: apri_database(tmp_path / "s.db", "k")), base_url="http://127.0.0.1")
    with open(FILE / "revolut.csv", "rb") as f:
        assert grezzo.post("/api/importa", data={"conto": "rv"}, files={"file": ("rv.csv", f, "text/csv")}).status_code == 403
    assert grezzo.post("/api/regole", json={"testo": "X", "categoria": "Altro"}).status_code == 403
    assert grezzo.patch("/api/conti/rv", json={"nome": "rubato"}).status_code == 403
    assert grezzo.delete("/api/regole/1").status_code == 403
    assert grezzo.get("/api/conti").status_code == 200  # le letture restano libere: senza CORS il sito non può leggerle


def test_sicurezza_in_sviluppo(client):
    assert client.get("/api/sicurezza").json() == {"esiste": True, "con_password": False, "sbloccata": True, "sviluppo": True}


def test_conto_di_risparmio(client):
    assert client.patch("/api/conti/rv", json={"risparmio": True}).json() == {"stato": "ok"}
    conti = {c["id"]: c for c in client.get("/api/conti").json()}
    assert conti["rv"]["risparmio"] is True and conti["uc"]["risparmio"] is False
    client.patch("/api/conti/rv", json={"risparmio": False})
    assert client.get("/api/conti").json()[1]["risparmio"] is False


def test_report(client):
    r = client.get("/api/report", params={"lunedi": "2026-10-19"}).json()
    assert (r["inizio"], r["fine"]) == ("2026-10-12", "2026-10-18") and r["speso"] > 0
    assert client.get("/api/report", params={"lunedi": "2026-10-20"}).status_code == 422
    assert client.get("/api/report", params={"lunedi": "ieri"}).status_code == 422
    elenco = client.get("/api/report/elenco").json()
    assert elenco[0]["lunedi"] >= "2026-10-26" and elenco[0]["pdf"] is False
    assert len(elenco) <= 12 and elenco == sorted(elenco, key=lambda x: x["lunedi"], reverse=True)
    assert "2026-08-03" in {x["lunedi"] for x in elenco} or len(elenco) == 12


def test_pdf_del_report(tmp_path):
    from datetime import date

    from portafoglio.pdf import crea_report_mancanti

    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    cartella = tmp_path / "Report"
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella_report=cartella)
    client = cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    assert client.get("/api/report/pdf", params={"lunedi": "2026-10-19"}).status_code == 404
    crea_report_mancanti(apri_database(tmp_path / "s.db", "k"), date(2026, 10, 19), cartella)
    risposta = client.get("/api/report/pdf", params={"lunedi": "2026-10-19"})
    assert risposta.status_code == 200 and risposta.headers["content-type"] == "application/pdf"
    assert risposta.content.startswith(b"%PDF-")
    # un percorso fuori dalla cartella dei report non si serve mai
    conn = apri_database(tmp_path / "s.db", "k")
    with conn:
        conn.execute("UPDATE report SET percorso_pdf = ? WHERE lunedi = '2026-10-19'", (str(tmp_path / "s.db"),))
    assert client.get("/api/report/pdf", params={"lunedi": "2026-10-19"}).status_code == 404


def test_movimenti_per_anno_e_anni_disponibili(client):
    anni = client.get("/api/anni").json()
    assert anni and anni == sorted(anni, reverse=True)
    tutti = client.get(f"/api/movimenti?anno={anni[0]}").json()
    assert tutti and all(m["data"].startswith(str(anni[0])) for m in tutti)
    assert client.get("/api/movimenti?anno=26").status_code == 422


@pytest.mark.parametrize("percorso,corpo", [
    ("/api/categorie", {"nome": "Casa2", "colore": "#123456", "parole": ["x"] * 5000}),
    ("/api/categorie", {"nome": "Casa2", "colore": "#123456", "parole": ["x" * 5000]}),
    ("/api/regole", {"testo": "abc", "categoria": "c" * 5000}),
])
def test_le_richieste_enormi_si_fermano_prima_del_database(client, percorso, corpo):
    # revisione 1/11: ogni campo che arriva da fuori ha un tetto, come gli altri modelli di web.py
    assert client.post(percorso, json=corpo).status_code == 422


def test_cambio_categoria_con_nome_enorme_rifiutato(client):
    impronta = client.get("/api/movimenti", params={"anno": 2026}).json()
    bersaglio = impronta[0]["impronta"] if impronta else "x"
    assert client.patch(f"/api/movimenti/{bersaglio}", json={"categoria": "c" * 5000}).status_code == 422
