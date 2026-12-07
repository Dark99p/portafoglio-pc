
from aiuti import cliente

from portafoglio.web import INDIRIZZO, PORTA, crea_app


def _client():
    return cliente(crea_app(), base_url="http://127.0.0.1")


def test_salute():
    risposta = _client().get("/api/salute")
    assert risposta.status_code == 200
    assert risposta.json() == {"stato": "ok", "versione": "0.1.0"}


def test_host_estraneo_rifiutato():
    risposta = _client().get("/api/salute", headers={"Host": "evil.example"})
    assert risposta.status_code == 400


def test_solo_questo_pc():
    assert INDIRIZZO == "127.0.0.1"
    assert PORTA == 8765


def test_niente_cors_permissivo():
    risposta = _client().get("/api/salute", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in risposta.headers


def test_prossimo_lunedi_alle_tre():
    from datetime import datetime

    from portafoglio.web import _prossimo_lunedi

    assert _prossimo_lunedi(datetime(2026, 10, 26, 2, 59)) == datetime(2026, 10, 26, 3, 0)  # lunedì prima delle 3
    assert _prossimo_lunedi(datetime(2026, 10, 26, 3, 0)) == datetime(2026, 11, 2, 3, 0)
    assert _prossimo_lunedi(datetime(2026, 10, 28, 15, 0)) == datetime(2026, 11, 2, 3, 0)


def _app_con_interfaccia(tmp_path):

    from portafoglio.database import apri_database
    from portafoglio.web import crea_app

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Portafoglio</title><div id=root>INTERFACCIA</div>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "segreto.txt").write_text("non servire", encoding="utf-8")
    apri_database(tmp_path / "p.db", "k").close()
    app = crea_app(lambda: apri_database(tmp_path / "p.db", "k"), cartella_interfaccia=dist)
    return cliente(app, base_url="http://127.0.0.1")


def test_il_motore_serve_l_interfaccia_compilata(tmp_path):
    client = _app_con_interfaccia(tmp_path)
    pagina = client.get("/")
    assert pagina.status_code == 200 and "INTERFACCIA" in pagina.text
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/salute").json()["stato"] == "ok"  # le API restano davanti
    assert client.get("/api/inesistente").status_code == 404
    for strano in ("/../segreto.txt", "/%2e%2e/segreto.txt", "/assets/../../segreto.txt"):
        assert "non servire" not in client.get(strano).text, strano


def test_intestazioni_di_sicurezza(tmp_path):
    client = _app_con_interfaccia(tmp_path)
    for indirizzo in ("/", "/api/salute"):
        h = client.get(indirizzo).headers
        assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and h["referrer-policy"] == "no-referrer"


def test_senza_interfaccia_compilata_solo_api(tmp_path):

    from portafoglio.database import apri_database
    from portafoglio.web import crea_app

    apri_database(tmp_path / "p.db", "k").close()
    client = cliente(crea_app(lambda: apri_database(tmp_path / "p.db", "k"), cartella_interfaccia=tmp_path / "manca"),
                        base_url="http://127.0.0.1")
    assert client.get("/").status_code == 404 and client.get("/api/salute").status_code == 200


def test_il_motore_dimostra_chi_e_con_il_segreto(tmp_path):
    import hashlib
    import hmac
    import json

    from portafoglio.database import apri_database
    from portafoglio.web import crea_app, scrivi_identita

    apri_database(tmp_path / "p.db", "k").close()
    app = crea_app(lambda: apri_database(tmp_path / "p.db", "k"))
    scrivi_identita(app, tmp_path)
    identita = json.loads((tmp_path / "motore.json").read_text(encoding="utf-8"))
    client = cliente(app, base_url="http://127.0.0.1")
    assert "prova" not in client.get("/api/salute").json()
    risposta = client.get("/api/salute", headers={"X-Prova": "ab" * 16}).json()
    atteso = hmac.new(bytes.fromhex(identita["segreto"]), bytes.fromhex("ab" * 16), hashlib.sha256).hexdigest()
    assert risposta["prova"] == atteso
    assert client.get("/api/salute", headers={"X-Prova": "non-esadecimale"}).status_code == 400


XML_OPERAZIONE = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><CalendarTrigger><StartBoundary>2026-10-26T20:30:00</StartBoundary><Enabled>true</Enabled>
    <ScheduleByWeek><DaysOfWeek><Wednesday /></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>
  </CalendarTrigger></Triggers>
</Task>"""


def test_legge_giorno_e_ora_dell_operazione_pianificata():
    from portafoglio.web import pianificazione_da_xml

    assert pianificazione_da_xml(XML_OPERAZIONE) == {"giorno": 2, "ora": "20:30"}
    assert pianificazione_da_xml("non è xml") is None
    assert pianificazione_da_xml('<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"/>') is None


def test_prossimo_aggiornamento_con_giorno_e_ora():
    from datetime import datetime

    from portafoglio.web import prossimo_aggiornamento

    assert prossimo_aggiornamento(datetime(2026, 10, 26, 18, 0), 2, "20:30") == datetime(2026, 10, 28, 20, 30)  # mercoledì
    assert prossimo_aggiornamento(datetime(2026, 10, 28, 21, 0), 2, "20:30") == datetime(2026, 11, 4, 20, 30)
    assert prossimo_aggiornamento(datetime(2026, 10, 26, 2, 0), 0, "03:00") == datetime(2026, 10, 26, 3, 0)


def test_scegliere_giorno_e_ora_dall_app(tmp_path, monkeypatch):

    from portafoglio import web
    from portafoglio.database import apri_database

    apri_database(tmp_path / "p.db", "k").close()
    chiamate = []
    stato = {"attuale": {"giorno": 0, "ora": "03:00"}}
    monkeypatch.setattr(web, "leggi_pianificazione", lambda: stato["attuale"])

    def finto(giorno: str, ora: str) -> None:
        chiamate.append((giorno, ora))
        stato["attuale"] = {"giorno": web.GIORNI_INGLESI.index(giorno), "ora": ora}

    monkeypatch.setattr(web, "esegui_pianifica", finto)
    client = cliente(web.crea_app(lambda: apri_database(tmp_path / "p.db", "k")), base_url="http://127.0.0.1",
                        headers={"X-Portafoglio": "1"})
    assert client.get("/api/aggiornamenti").json()["giorno"] == 0
    fatto = client.post("/api/aggiornamenti/pianifica", json={"giorno": 2, "ora": "20:30"})
    assert fatto.status_code == 200 and chiamate == [("Wednesday", "20:30")]
    stato_dopo = client.get("/api/aggiornamenti").json()
    assert (stato_dopo["giorno"], stato_dopo["ora"], stato_dopo["pianificato"]) == (2, "20:30", True)
    assert "T20:30:00" in stato_dopo["prossimo"]
    for sbagliato in ({"giorno": 7, "ora": "20:30"}, {"giorno": 2, "ora": "25:00"}, {"giorno": 2, "ora": "20:31"},
                      {"giorno": 2, "ora": "20:30; Remove-Item C:\\"}, {"giorno": "Monday", "ora": "03:00"}):
        assert client.post("/api/aggiornamenti/pianifica", json=sbagliato).status_code == 422, sbagliato
    assert len(chiamate) == 1


def test_xml_di_schtasks_come_lo_scrive_davvero_windows():
    """schtasks dichiara UTF-16 ma scrive byte normali (con \r\r\n): va letto lo stesso."""
    from portafoglio.web import pianificazione_da_byte

    grezzo = XML_OPERAZIONE.replace("\n", "\r\r\n").encode("cp1252")
    assert pianificazione_da_byte(grezzo) == {"giorno": 2, "ora": "20:30"}
    assert pianificazione_da_byte(XML_OPERAZIONE.encode("utf-16")) == {"giorno": 2, "ora": "20:30"}  # con BOM
    assert pianificazione_da_byte(b"") is None
