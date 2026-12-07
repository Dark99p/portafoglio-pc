import base64
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from portafoglio.enable_banking import ChiaveMancante, ClienteEB, ErroreBanca, converti, firma_jwt
from portafoglio.lettori import MovimentoGrezzo

APP_ID = "00000000-1111-2222-3333-444444444444"  # finto


def _b64(parte: str) -> bytes:
    return base64.urlsafe_b64decode(parte + "=" * (-len(parte) % 4))


@pytest.fixture(scope="module")
def chiave() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def file_chiave(tmp_path, chiave):
    percorso = tmp_path / "prova.pem"
    percorso.write_bytes(
        chiave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return percorso


class Trasporto:
    """Banca finta: registra le richieste e risponde con quello che le si prepara."""

    def __init__(self, *risposte: tuple[int, object]) -> None:
        self.risposte = list(risposte)
        self.richieste: list[tuple[str, str, dict[str, str], object]] = []

    def __call__(self, metodo: str, url: str, intestazioni: dict[str, str], corpo: bytes | None) -> tuple[int, bytes]:
        self.richieste.append((metodo, url, intestazioni, json.loads(corpo) if corpo else None))
        stato, dati = self.risposte.pop(0)
        return stato, json.dumps(dati).encode()


def test_firma_jwt_verificabile_con_la_chiave_pubblica(chiave, file_chiave):
    token = firma_jwt(APP_ID, file_chiave.read_bytes(), adesso=1_800_000_000)
    testa, corpo, firma = token.split(".")
    assert json.loads(_b64(testa)) == {"typ": "JWT", "alg": "RS256", "kid": APP_ID}
    assert json.loads(_b64(corpo)) == {
        "iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": 1_800_000_000, "exp": 1_800_003_600,
    }
    chiave.public_key().verify(_b64(firma), f"{testa}.{corpo}".encode(), padding.PKCS1v15(), hashes.SHA256())


def test_avvia_manda_il_consenso_e_rende_l_indirizzo(file_chiave):
    t = Trasporto((200, {"url": "https://tilisy.enablebanking.com/welcome?x=1", "authorization_id": "a1"}))
    cliente = ClienteEB(APP_ID, file_chiave, trasporto=t)
    url = cliente.avvia("Mock ASPSP", "FI", "stato123", "2027-04-23T00:00:00+00:00")
    assert url == "https://tilisy.enablebanking.com/welcome?x=1"
    metodo, indirizzo, intestazioni, corpo = t.richieste[0]
    assert (metodo, indirizzo) == ("POST", "https://api.enablebanking.com/auth")
    assert intestazioni["Authorization"].startswith("Bearer ")
    assert corpo == {
        "access": {"valid_until": "2027-04-23T00:00:00+00:00"},
        "aspsp": {"name": "Mock ASPSP", "country": "FI"},
        "state": "stato123",
        "redirect_url": "https://localhost:8443/enablebanking/callback",
        "psu_type": "personal",
    }


def test_banche_del_paese(file_chiave):
    t = Trasporto((200, {"aspsps": [{"name": "Mock ASPSP", "country": "FI"}, {"name": "Altra", "country": "FI"}]}))
    assert ClienteEB(APP_ID, file_chiave, trasporto=t).banche("FI") == ["Altra", "Mock ASPSP"]
    assert t.richieste[0][1] == "https://api.enablebanking.com/aspsps?country=FI&psu_type=personal"


def test_movimenti_segue_le_pagine(file_chiave):
    t = Trasporto(
        (200, {"transactions": [{"entry_reference": "1"}], "continuation_key": "k2"}),
        (200, {"transactions": [{"entry_reference": "2"}], "continuation_key": None}),
    )
    righe = ClienteEB(APP_ID, file_chiave, trasporto=t).movimenti("uid-1", "2026-07-01", "2026-10-25")
    assert [r["entry_reference"] for r in righe] == ["1", "2"]
    assert t.richieste[0][1] == "https://api.enablebanking.com/accounts/uid-1/transactions?date_from=2026-07-01&date_to=2026-10-25"
    assert t.richieste[1][1].endswith("&continuation_key=k2")


def test_saldo_preferisce_quello_contabile(file_chiave):
    t = Trasporto((200, {"balances": [
        {"balance_type": "ITAV", "balance_amount": {"amount": "99.00", "currency": "EUR"}},
        {"balance_type": "CLBD", "balance_amount": {"amount": "1234.56", "currency": "EUR"}},
    ]}))
    assert ClienteEB(APP_ID, file_chiave, trasporto=t).saldo("uid-1") == 123456


def test_errore_della_banca_senza_dettagli_grezzi(file_chiave):
    t = Trasporto((401, {"message": "segreto interno", "code": 401}))
    with pytest.raises(ErroreBanca) as errore:
        ClienteEB(APP_ID, file_chiave, trasporto=t).crea_sessione("codice")
    assert "segreto" not in str(errore.value) and "401" in str(errore.value)


def test_chiave_mancante(tmp_path):
    with pytest.raises(ChiaveMancante):
        ClienteEB(APP_ID, tmp_path / "non-esiste.pem", trasporto=Trasporto()).banche("FI")


def test_converti_uscita_entrata_e_in_attesa():
    uscita = {
        "entry_reference": "r1", "status": "BOOK", "credit_debit_indicator": "DBIT", "booking_date": "2026-10-20",
        "transaction_amount": {"amount": "12.50", "currency": "EUR"}, "creditor": {"name": "Supermercato Prova"},
        "remittance_information": ["Spesa"],
    }
    assert converti(uscita) == MovimentoGrezzo("2026-10-20", "Supermercato Prova · Spesa", -1250, "r1")
    entrata = {
        "status": "BOOK", "credit_debit_indicator": "CRDT", "value_date": "2026-10-21",
        "transaction_amount": {"amount": "1500", "currency": "EUR"}, "debtor": {"name": "Ditta Finta"},
    }
    assert converti(entrata) == MovimentoGrezzo("2026-10-21", "Ditta Finta", 150000, "")
    assert converti({**uscita, "status": "PDNG"}) is None
    assert converti({**uscita, "transaction_amount": {"amount": "1,5"}}) is None
    assert converti({**uscita, "booking_date": "2026-02-31"}) is None


def test_trasporto_vero_rifiuta_altri_indirizzi():
    from portafoglio.enable_banking import _https

    for url in ("http://api.enablebanking.com/aspsps", "https://api.enablebanking.com.esempio.it/x", "file:///c:/x"):
        with pytest.raises(ErroreBanca):
            _https("GET", url, {}, None)


def test_app_vera_in_produzione_e_prova_in_sandbox(monkeypatch):
    from portafoglio.enable_banking import APP_ID_PRODUZIONE, APP_ID_SANDBOX, app_id, in_sandbox

    monkeypatch.delenv("PORTAFOGLIO_EB_AMBIENTE")
    monkeypatch.delenv("PORTAFOGLIO_EB_APP_ID", raising=False)
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)
    assert (in_sandbox(), app_id()) == (False, APP_ID_PRODUZIONE)  # app vera: le banche vere
    monkeypatch.setenv("PORTAFOGLIO_CHIAVE", "sviluppo-solo-dati-di-prova")
    assert (in_sandbox(), app_id()) == (True, APP_ID_SANDBOX)  # database di prova: banche finte
    monkeypatch.setenv("PORTAFOGLIO_EB_AMBIENTE", "produzione")
    assert in_sandbox() is False
    monkeypatch.setenv("PORTAFOGLIO_EB_APP_ID", "00000000-0000-0000-0000-000000000000")
    assert app_id() == "00000000-0000-0000-0000-000000000000"


def test_saldo_rovinato_non_ferma_l_aggiornamento(file_chiave):
    # revisione 1/11: un saldo senza importo era un KeyError (errore 500), ora semplicemente non c'è
    t = Trasporto((200, {"balances": [{"balance_type": "CLBD", "balance_amount": {"currency": "EUR"}}]}))
    assert ClienteEB(APP_ID, file_chiave, trasporto=t).saldo("uid-1") is None


@pytest.mark.parametrize("url", ["javascript:alert(1)", "http://banca.example/auth", "data:text/html,x", "", None])
def test_indirizzo_della_banca_solo_https(file_chiave, url):
    # revisione 3/11: l'indirizzo finisce in window.open e in un link dell'interfaccia: solo https
    t = Trasporto((200, {"url": url}))
    with pytest.raises(ErroreBanca):
        ClienteEB(APP_ID, file_chiave, trasporto=t).avvia("Banca", "IT", "stato", "2027-01-01")


def test_indirizzo_https_della_banca_passa(file_chiave):
    t = Trasporto((200, {"url": "https://tilisy.enablebanking.com/welcome?x=1"}))
    assert ClienteEB(APP_ID, file_chiave, trasporto=t).avvia("Banca", "IT", "stato", "2027-01-01").startswith("https://")
