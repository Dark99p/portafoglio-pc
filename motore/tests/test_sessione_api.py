"""Token di sessione: con l'app sbloccata, solo la finestra aperta dall'avvio parla con le API (review 26/10, punto 1)."""

import json

from fastapi.testclient import TestClient

from portafoglio.avvio import indirizzo_di_accesso
from portafoglio.database import apri_database
from portafoglio.web import COOKIE_SESSIONE, crea_app, scrivi_identita, token_sessione


def _app(tmp_path):
    return crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella=tmp_path / "dati")


def test_un_programma_del_pc_senza_il_token_non_legge_i_movimenti(tmp_path):
    client = TestClient(_app(tmp_path), base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    risposta = client.get("/api/movimenti")
    assert risposta.status_code == 401
    assert "riapri Portafoglio" in risposta.json()["detail"]
    assert client.post("/api/categorie", json={"nome": "X", "colore": "#123456"}).status_code == 401


def test_un_token_sbagliato_non_basta(tmp_path):
    client = TestClient(_app(tmp_path), base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    client.cookies.set(COOKIE_SESSIONE, "0" * 64)
    assert client.get("/api/movimenti").status_code == 401


def test_la_salute_risponde_anche_senza_token(tmp_path):
    # serve all'avvio per riconoscere il motore (che si prova con l'HMAC, non con il token)
    client = TestClient(_app(tmp_path), base_url="http://127.0.0.1")
    assert client.get("/api/salute").status_code == 200


def test_il_token_giusto_diventa_un_cookie_e_l_indirizzo_lo_perde(tmp_path):
    app = _app(tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"}, follow_redirects=False)
    risposta = client.get(f"/api/sessione?t={token_sessione(app)}")
    assert risposta.status_code == 303
    assert risposta.headers["location"] == "/"
    cookie = risposta.headers["set-cookie"].lower()
    assert f"{COOKIE_SESSIONE}=" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert client.get("/api/movimenti").status_code == 200


def test_il_token_sbagliato_non_da_il_cookie(tmp_path):
    client = TestClient(_app(tmp_path), base_url="http://127.0.0.1", follow_redirects=False)
    risposta = client.get("/api/sessione?t=" + "a" * 64)
    assert risposta.status_code == 401
    assert "set-cookie" not in risposta.headers


def test_ogni_avvio_ha_un_token_diverso(tmp_path):
    assert token_sessione(_app(tmp_path)) != token_sessione(_app(tmp_path))


def test_l_avvio_apre_l_indirizzo_con_il_token_del_motore_acceso(tmp_path):
    app = _app(tmp_path)
    scrivi_identita(app, tmp_path / "dati")
    indirizzo = indirizzo_di_accesso(cartella=tmp_path / "dati")
    assert indirizzo == f"http://127.0.0.1:8765/api/sessione?t={token_sessione(app)}"
    # in sviluppo si entra dall'interfaccia di Vite (il cookie vale per 127.0.0.1 su ogni porta)
    assert indirizzo_di_accesso("http://127.0.0.1:5173", tmp_path / "dati").startswith("http://127.0.0.1:5173/api/sessione?t=")
    # il token non è scritto in motore.json: si ricava dal segreto, che è già lì
    assert token_sessione(app) not in json.loads((tmp_path / "dati" / "motore.json").read_text(encoding="utf-8")).values()
