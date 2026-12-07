import re
from datetime import date

import pytest

from portafoglio.database import apri_database
from portafoglio.pdf import crea_report_mancanti, scrivi_pdf
from portafoglio.report import report_settimana


@pytest.fixture
def conn(tmp_path):
    c = apri_database(tmp_path / "r.db", "k")
    with c:
        c.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('bb', 'Buddy Bank', 'x', '#0d9488', '2026-01-01')")
        c.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
            " VALUES (?, 'bb', ?, ?, ?, ?, 'banca', 'x')",
            [("1", "2026-09-29", "Esselunga", -4180, "Spesa alimentare"), ("2", "2026-10-14", "Zalando · Felpa −10%", -5999, None)],
        )
    return c


def test_scrive_un_pdf_vero(conn, tmp_path):
    percorso = tmp_path / "r.pdf"
    scrivi_pdf(report_settimana(conn, date(2026, 10, 19)), percorso)
    dati = percorso.read_bytes()
    assert dati.startswith(b"%PDF-") and dati.rstrip().endswith(b"%%EOF") and len(dati) > 1500
    assert b"Report 2026-10-19" in dati  # titolo nei metadati


def test_crea_i_report_delle_settimane_perse_una_volta_sola(conn, tmp_path):
    cartella = tmp_path / "Report"
    # primo movimento il 29/9 (settimana del 28/9): i report vanno dal 5/10 all'ultimo lunedì passato
    fatti = crea_report_mancanti(conn, date(2026, 10, 21), cartella)
    assert fatti == [date(2026, 10, 5), date(2026, 10, 12), date(2026, 10, 19)]
    assert sorted(p.name for p in cartella.iterdir()) == [
        "Report 2026-10-05.pdf", "Report 2026-10-12.pdf", "Report 2026-10-19.pdf",
    ]
    assert crea_report_mancanti(conn, date(2026, 10, 25), cartella) == []
    assert crea_report_mancanti(conn, date(2026, 10, 26), cartella) == [date(2026, 10, 26)]
    assert conn.execute("SELECT count(*) FROM report WHERE percorso_pdf != ''").fetchone()[0] == 4


def test_dopo_mesi_spento_al_massimo_8_settimane(conn, tmp_path):
    assert len(crea_report_mancanti(conn, date(2027, 3, 1), tmp_path)) == 8


def test_senza_movimenti_nessun_report(tmp_path):
    vuoto = apri_database(tmp_path / "v.db", "k")
    assert crea_report_mancanti(vuoto, date(2026, 10, 26), tmp_path) == []


def test_pdf_dell_esportazione(tmp_path):
    from portafoglio.esportazioni import PARTI, raccogli
    from portafoglio.pdf import scrivi_pdf_esportazione
    from portafoglio.sviluppo import crea_database_di_sviluppo

    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    db = apri_database(tmp_path / "s.db", "k")
    completo, breve = tmp_path / "tutto.pdf", tmp_path / "riepilogo.pdf"
    scrivi_pdf_esportazione(raccogli(db, ["2026-09", "2026-10"], set(PARTI)), completo)
    scrivi_pdf_esportazione(raccogli(db, ["2026-10"], {"riepilogo"}), breve)
    dati = completo.read_bytes()
    assert dati.startswith(b"%PDF-") and b"Esportazione 2026-09 2026-10" in dati
    assert len(re.findall(rb"/Type\s*/Page[^s]", dati)) >= 2  # due mesi di movimenti: più pagine
    assert len(dati) > len(breve.read_bytes())
