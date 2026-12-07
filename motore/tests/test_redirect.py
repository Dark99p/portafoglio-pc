"""Nessun redirect seguito: la firma di Enable Banking non deve mai arrivare a un altro server (review 26/10, punto 2)."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from portafoglio import enable_banking, modello


class _Server:
    """Un server locale che risponde sempre con lo stesso codice e annota le intestazioni ricevute."""

    def __init__(self, codice: int, verso: str = "") -> None:
        self.ricevute: list[dict[str, str]] = []
        ricevute = self.ricevute

        class Gestore(BaseHTTPRequestHandler):
            def _rispondi(self) -> None:
                ricevute.append(dict(self.headers))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))  # senza leggerlo il client può ricevere un reset
                self.send_response(codice)
                if verso:
                    self.send_header("Location", verso)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_GET = do_POST = _rispondi

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Gestore)
        self.indirizzo = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chiudi(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def altro_sito():
    server = _Server(200)
    yield server
    server.chiudi()


def test_enable_banking_non_segue_un_redirect_con_la_firma(altro_sito, monkeypatch):
    rimbalzo = _Server(302, altro_sito.indirizzo + "/ruba")
    try:
        monkeypatch.setattr(enable_banking, "BASE", rimbalzo.indirizzo)  # al posto di https://api.enablebanking.com
        with pytest.raises(enable_banking.ErroreBanca, match="inattesa"):
            enable_banking._https("GET", rimbalzo.indirizzo + "/accounts", {"Authorization": "Bearer firma-segreta"}, None)
    finally:
        rimbalzo.chiudi()
    assert len(rimbalzo.ricevute) == 1
    assert altro_sito.ricevute == []


@pytest.mark.parametrize("codice", [301, 303, 307, 308])
def test_nessun_tipo_di_redirect(altro_sito, monkeypatch, codice):
    rimbalzo = _Server(codice, altro_sito.indirizzo + "/ruba")
    try:
        monkeypatch.setattr(enable_banking, "BASE", rimbalzo.indirizzo)
        with pytest.raises(enable_banking.ErroreBanca):
            enable_banking._https("POST", rimbalzo.indirizzo + "/auth", {"Authorization": "Bearer x"}, b"{}")
    finally:
        rimbalzo.chiudi()
    assert altro_sito.ricevute == []


def test_il_modello_locale_non_segue_un_redirect(altro_sito):
    rimbalzo = _Server(302, altro_sito.indirizzo + "/altrove")
    try:
        with pytest.raises(OSError):
            modello._http(rimbalzo.indirizzo + "/api/chat", b"{}")
    finally:
        rimbalzo.chiudi()
    assert altro_sito.ricevute == []
