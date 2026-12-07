import json
import sys
from datetime import date
from typing import Any

import pytest

from portafoglio import cassaforte
from portafoglio.collegamento import salva_sessione
from portafoglio.database import apri_database
from portafoglio.enable_banking import ErroreBanca
from portafoglio.notturno import esegui, prepara_notte, svuota_cassetta

PW = "Casa#2026xyz"
SESSIONE = {
    "session_id": "s1", "access": {"valid_until": "2027-04-23T00:00:00+00:00"},
    "accounts": [{"uid": "u1", "identification_hash": "h1", "account_id": {"iban": "IT00X0000000000000000001234"},
                  "cash_account_type": "CACC"}],
}


class BancaFinta:
    def __init__(self, guasta: bool = False) -> None:
        self.guasta = guasta

    def saldo(self, uid: str) -> int | None:
        return 100000

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        if self.guasta:
            raise ErroreBanca("Enable Banking ha risposto con un errore (401).")
        return [{"entry_reference": "n1", "status": "BOOK", "credit_debit_indicator": "DBIT", "booking_date": "2026-10-23",
                 "transaction_amount": {"amount": "33.10", "currency": "EUR"}, "creditor": {"name": "Esselunga Segreta"}}]


class Notifiche(list):
    def __call__(self, titolo: str, testo: str) -> None:
        self.append((titolo, testo))


@pytest.fixture(autouse=True)
def argon_veloce(monkeypatch):
    monkeypatch.setattr(cassaforte, "PARAMETRI_ARGON2", {"time_cost": 1, "memory_cost": 8, "parallelism": 1})
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)


def _prepara(tmp_path):
    chiave, _ = cassaforte.crea(tmp_path / "chiavi.json", PW)
    conn = apri_database(tmp_path / "portafoglio.db", chiave)
    salva_sessione(conn, SESSIONE, "Buddy Bank", "IT", "2026-10-20T10:00:00")
    prepara_notte(conn, tmp_path)
    return chiave, conn


def test_con_la_password_la_notte_chiude_i_dati_nella_cassetta(tmp_path):
    _, conn = _prepara(tmp_path)
    notifiche = Notifiche()
    esito = esegui(tmp_path, BancaFinta(), "2026-10-26T03:00:00", notifica=notifiche, cartella_report=tmp_path / "R")
    assert esito["modo"] == "cassetta" and esito["esito"] == "ok"
    buste = list((tmp_path / "posta").glob("*.bin"))
    assert len(buste) == 1 and b"Esselunga" not in buste[0].read_bytes()
    assert conn.execute("SELECT count(*) FROM movimenti").fetchone()[0] == 0  # il database resta chiuso
    assert notifiche == [("Portafoglio", "Movimenti nuovi scaricati. Apri Portafoglio per vedere il report.")]
    log = (tmp_path / "notturno.log").read_text(encoding="utf-8")
    assert "esito=ok" in log and "Esselunga" not in log and "33" not in log

    # allo sblocco la cassetta si svuota nel database e nascono i report
    assert svuota_cassetta(conn, tmp_path, date(2026, 10, 26), tmp_path / "R") == {"buste": 1, "nuovi": 1}
    assert not list((tmp_path / "posta").glob("*.bin"))
    assert conn.execute("SELECT descrizione, importo_cent, origine FROM movimenti").fetchone() == ("Esselunga Segreta", -3310, "banca")
    assert (tmp_path / "R" / "Report 2026-10-26.pdf").is_file()
    assert conn.execute("SELECT esito, nuovi FROM aggiornamenti").fetchall() == [("ok", 1)]


def test_collegamenti_json_senza_dati_personali(tmp_path):
    _prepara(tmp_path)
    testo = (tmp_path / "collegamenti.json").read_text(encoding="utf-8")
    dati = json.loads(testo)
    assert dati["conti"][0]["uid"] == "u1" and "IT00X" not in testo and "Buddy" not in testo


def test_errore_della_banca_di_notte(tmp_path):
    _prepara(tmp_path)
    notifiche = Notifiche()
    esito = esegui(tmp_path, BancaFinta(guasta=True), "2026-10-26T03:00:00", notifica=notifiche, cartella_report=tmp_path / "R")
    assert esito["esito"] == "errore" and "401" in esito["messaggio"]
    assert notifiche[0][1].startswith("Aggiornamento non riuscito")
    assert not list((tmp_path / "posta").glob("*.bin"))


def test_senza_password_ancora_impostata_non_fa_nulla(tmp_path):
    esito = esegui(tmp_path, BancaFinta(), "2026-10-26T03:00:00", notifica=Notifiche(), cartella_report=tmp_path / "R")
    assert esito["esito"] == "saltato"


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI esiste solo su Windows")
def test_senza_password_fa_tutto_subito(tmp_path):
    chiave, conn = _prepara(tmp_path)
    cassaforte.disattiva_password(tmp_path / "chiavi.json", PW)
    conn.close()
    esito = esegui(tmp_path, BancaFinta(), "2026-10-26T03:00:00", notifica=Notifiche(), cartella_report=tmp_path / "R")
    assert esito["modo"] == "diretto" and esito["nuovi"] == 1
    conn = apri_database(tmp_path / "portafoglio.db", chiave)
    assert conn.execute("SELECT count(*) FROM movimenti").fetchone()[0] == 1
    assert (tmp_path / "R" / "Report 2026-10-26.pdf").is_file()


def test_la_notifica_non_mette_i_testi_nello_script(monkeypatch):
    from portafoglio import notturno

    chiamate = []
    monkeypatch.setattr(notturno.subprocess, "run", lambda args, **k: chiamate.append((args, k["env"])))
    notturno.notifica_windows("Portafoglio", r"testo'; Remove-Item C:\ -Recurse #")
    args, env = chiamate[0]
    assert "Remove-Item" not in " ".join(args) and env["PF_TESTO"].startswith("testo'")


def test_busta_senza_campi_messa_da_parte(tmp_path):
    from portafoglio.cassetta import chiudi

    _, conn = _prepara(tmp_path)
    (tmp_path / "posta").mkdir(exist_ok=True)
    (tmp_path / "posta" / "a.bin").write_bytes(chiudi(b'{"senza": "campi"}', (tmp_path / "cassetta.pub").read_bytes()))
    (tmp_path / "posta" / "b.bin").write_bytes(b"spazzatura")
    assert svuota_cassetta(conn, tmp_path, date(2026, 10, 26), tmp_path / "R") == {"buste": 0, "nuovi": 0}
    assert sorted(p.name for p in (tmp_path / "posta").iterdir()) == ["a.rovinata", "b.rovinata"]
