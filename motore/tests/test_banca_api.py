from typing import Any
from urllib.parse import urlencode

import pytest
from aiuti import cliente

from portafoglio.database import apri_database
from portafoglio.enable_banking import INDIRIZZO_RITORNO, ChiaveMancante, ErroreBanca
from portafoglio.web import crea_app

SESSIONE = {
    "session_id": "sess-1",
    "access": {"valid_until": "2027-04-23T00:00:00+00:00"},
    "accounts": [{"uid": "uid-a", "account_id": {"iban": "FI0000000000001234"}, "name": "Conto prova", "currency": "EUR"}],
}


class BancaFinta:
    def __init__(self, pronta: bool = True) -> None:
        self._pronta = pronta
        self.stati: list[str] = []
        self.scadenze: list[str] = []
        self.chiuse: list[str] = []

    def pronta(self) -> bool:
        return self._pronta

    def banche(self, paese: str) -> list[str]:
        if not self._pronta:
            raise ChiaveMancante("Manca la chiave di Enable Banking (x.pem).")
        return ["Mock ASPSP"] if paese == "FI" else []

    def avvia(self, banca: str, paese: str, stato: str, valido_fino: str) -> str:
        self.stati.append(stato)
        self.scadenze.append(valido_fino)
        return "https://tilisy.enablebanking.com/welcome?sessionid=finto"

    def crea_sessione(self, codice: str) -> dict[str, Any]:
        if codice != "codice-buono":
            raise ErroreBanca("Enable Banking ha risposto con un errore (422).")
        return SESSIONE

    def saldo(self, uid: str) -> int | None:
        return 250000

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        return [{"entry_reference": "a1", "status": "BOOK", "credit_debit_indicator": "DBIT", "booking_date": al,
                 "transaction_amount": {"amount": "12.00", "currency": "EUR"}, "creditor": {"name": "Esselunga Prova"}}]

    def chiudi_sessione(self, sessione: str) -> None:
        self.chiuse.append(sessione)


@pytest.fixture
def banca():
    return BancaFinta()


@pytest.fixture
def client(tmp_path, banca):
    apri_database(tmp_path / "p.db", "k").close()
    app = crea_app(lambda: apri_database(tmp_path / "p.db", "k"), banca=lambda: banca)
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def _ritorno(**parametri: str) -> str:
    return f"{INDIRIZZO_RITORNO}?{urlencode(parametri)}"


def test_flusso_completo(client, banca):
    assert client.get("/api/banca/stato").json() == {"pronta": True, "sandbox": True, "collegamenti": []}
    assert client.get("/api/banca/banche", params={"paese": "FI"}).json() == ["Mock ASPSP"]
    avvio = client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    assert avvio.json() == {"url": "https://tilisy.enablebanking.com/welcome?sessionid=finto"}
    stato = banca.stati[0]
    assert len(stato) >= 24
    fatto = client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=stato, code="codice-buono")})
    assert fatto.status_code == 200
    from datetime import date

    oggi = date.today().isoformat()
    assert fatto.json() == {"conti": ["mock-aspsp-1234"], "nuovi": 1, "doppioni": 0, "storico": {"mock-aspsp-1234": oggi}}
    conti = {c["id"]: c for c in client.get("/api/conti").json()}
    assert conti["mock-aspsp-1234"]["saldo"] == 250000 and conti["mock-aspsp-1234"]["collegato"] is True
    assert client.get("/api/banca/stato").json()["collegamenti"][0]["conti"] == ["mock-aspsp-1234"]
    assert client.post("/api/banca/aggiorna").json() == {"conti": 1, "nuovi": 0, "doppioni": 1, "storico": {}}
    # lo stesso indirizzo non vale due volte
    assert client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=stato, code="codice-buono")}).status_code == 400
    assert client.delete("/api/banca/collegamenti/sess-1").status_code == 204
    assert banca.chiuse == ["sess-1"]
    assert client.get("/api/banca/stato").json()["collegamenti"] == []
    assert client.get("/api/conti").json()[0]["collegato"] is False


@pytest.mark.parametrize("indirizzo", [
    "https://esempio.it/enablebanking/callback?state=x&code=codice-buono",
    _ritorno(state="inventato", code="codice-buono"),
    _ritorno(code="codice-buono"),
    "non è un indirizzo",
])
def test_indirizzi_rifiutati(client, indirizzo):
    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    risposta = client.post("/api/banca/completa", json={"indirizzo": indirizzo})
    assert risposta.status_code == 400


def test_la_banca_rifiuta(client, banca):
    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    risposta = client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=banca.stati[0], error="access_denied")})
    assert risposta.status_code == 400 and "rifiutato" in risposta.json()["detail"]


def test_codice_non_valido_e_errore_della_banca(client, banca):
    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    risposta = client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=banca.stati[0], code="scaduto")})
    assert risposta.status_code == 502 and "422" in risposta.json()["detail"]


def test_chiave_mancante(tmp_path):
    apri_database(tmp_path / "p.db", "k").close()
    finta = BancaFinta(pronta=False)
    client = cliente(crea_app(lambda: apri_database(tmp_path / "p.db", "k"), banca=lambda: finta),
                        base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    assert client.get("/api/banca/stato").json()["pronta"] is False
    risposta = client.get("/api/banca/banche", params={"paese": "FI"})
    assert risposta.status_code == 404 and "chiave" in risposta.json()["detail"]


def test_paese_non_valido(client):
    assert client.get("/api/banca/banche", params={"paese": "Finlandia"}).status_code == 422
    assert client.post("/api/banca/collega", json={"banca": "", "paese": "FI"}).status_code == 422


def test_consenso_sotto_il_massimo_di_180_giorni(client, banca):
    from datetime import UTC, datetime, timedelta

    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    scadenza = datetime.fromisoformat(banca.scadenze[0])
    # le banche rifiutano più di 15552000 secondi (180 giorni): serve margine per l'orologio del PC
    assert timedelta(days=178) < scadenza - datetime.now(UTC) <= timedelta(days=179)



def test_aggiornamenti_e_aggiorna_adesso(client, banca, tmp_path, monkeypatch):
    from portafoglio import web

    monkeypatch.setattr(web, "leggi_pianificazione", lambda: None)
    stato = client.get("/api/aggiornamenti").json()
    assert stato["ultimi"] == [] and stato["pianificato"] is False
    assert stato["prossimo"].endswith("T03:00:00") and "Report" in stato["cartella_report"]
    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=banca.stati[0], code="codice-buono")})
    fatto = client.post("/api/aggiornamenti/ora").json()
    assert fatto["nuovi"] == 0 and isinstance(fatto["report"], list)
    ultimi = client.get("/api/aggiornamenti").json()["ultimi"]
    assert ultimi[0]["esito"] == "ok" and ultimi[0]["messaggio"] == "aggiornato a mano"


def test_aggiorna_adesso_con_la_banca_guasta(client, banca, monkeypatch):
    client.post("/api/banca/collega", json={"banca": "Mock ASPSP", "paese": "FI"})
    client.post("/api/banca/completa", json={"indirizzo": _ritorno(state=banca.stati[0], code="codice-buono")})

    def guasta(*a):
        raise ErroreBanca("Enable Banking ha risposto con un errore (401).")

    monkeypatch.setattr(banca, "movimenti", guasta)
    assert client.post("/api/aggiornamenti/ora").status_code == 502
    assert client.get("/api/aggiornamenti").json()["ultimi"][0]["esito"] == "errore"
