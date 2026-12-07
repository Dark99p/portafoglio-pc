from datetime import date

import pytest

from portafoglio.database import apri_database
from portafoglio.report import lunedi_di, report_settimana


@pytest.fixture
def conn(tmp_path):
    c = apri_database(tmp_path / "r.db", "k")
    with c:
        c.executemany(
            "INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale, risparmio) VALUES (?, ?, 'x', ?, '2026-01-01', ?)",
            [("bb", "Buddy Bank", "#0d9488", 0), ("rv", "Revolut", "#7c3aed", 0), ("em", "Revolut", "#2563eb", 1)],
        )
        c.execute("UPDATE conti SET nome = 'Emergenze' WHERE id = 'em'")
        righe = [
            # settimana 12-18 ottobre 2026 (report di lunedì 19)
            ("1", "bb", "2026-10-12", "Esselunga", -4180, "Spesa alimentare"),
            ("2", "rv", "2026-10-14", "Zalando · Felpa", -5999, "Acquisti online"),
            ("3", "rv", "2026-10-15", "Pizzeria Da Gino", -1850, "Ristoranti e bar"),
            ("4", "bb", "2026-10-16", "Tabacchi", -500, None),
            ("5", "rv", "2026-10-17", "To EUR Emergenze", -10000, "Trasferimento tra conti"),
            ("6", "em", "2026-10-17", "From EUR", 10000, "Trasferimento tra conti"),
            ("7", "em", "2026-10-18", "Commissione", -100, None),
            ("8", "bb", "2026-10-13", "Stipendio", 150000, "Entrate"),
            # settimana prima (5-11 ottobre)
            ("9", "bb", "2026-10-06", "Coop", -3000, "Spesa alimentare"),
            # inizio ottobre e settembre, per "il mese finora"
            ("10", "bb", "2026-10-01", "Affitto", -42000, "Casa e bollette"),
            ("11", "bb", "2026-09-10", "Affitto", -42000, "Casa e bollette"),
            ("12", "bb", "2026-09-25", "Fuori dal confronto", -9999, "Altro"),
        ]
        c.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
            " VALUES (?, ?, ?, ?, ?, ?, 'banca', 'x')",
            righe,
        )
    return c


def test_lunedi_di():
    assert lunedi_di(date(2026, 10, 19)) == date(2026, 10, 19)
    assert lunedi_di(date(2026, 10, 25)) == date(2026, 10, 19)


def test_report_della_settimana(conn):
    r = report_settimana(conn, date(2026, 10, 19))
    assert (r["inizio"], r["fine"], r["lunedi"]) == ("2026-10-12", "2026-10-18", "2026-10-19")
    assert r["speso"] == 4180 + 5999 + 1850 + 500  # senza trasferimenti, entrate e conti di risparmio
    assert (r["speso_prima"], r["differenza"]) == (3000, 12529 - 3000)
    assert r["per_conto"] == [
        {"id": "rv", "nome": "Revolut", "colore": "#7c3aed", "speso": 7849},
        {"id": "bb", "nome": "Buddy Bank", "colore": "#0d9488", "speso": 4680},
    ]
    assert [(c["categoria"], c["speso"]) for c in r["per_categoria"]] == [
        ("Acquisti online", 5999), ("Spesa alimentare", 4180), ("Ristoranti e bar", 1850), ("Da controllare", 500),
    ]
    assert [(s["descrizione"], s["importo"], s["conto"]) for s in r["piu_alte"]] == [
        ("Zalando · Felpa", 5999, "Revolut"), ("Esselunga", 4180, "Buddy Bank"), ("Pizzeria Da Gino", 1850, "Revolut"),
    ]
    # ottobre fino al 18 contro settembre fino al 18
    assert r["mese"] == {"nome": "2026-10", "giorni": 18, "speso": 42000 + 3000 + 12529, "prima": 42000}


def test_settimana_senza_spese(conn):
    r = report_settimana(conn, date(2026, 8, 3))
    assert r["speso"] == 0 and r["per_conto"][0]["speso"] == 0 and r["per_categoria"] == [] and r["piu_alte"] == []


def test_solo_un_lunedi(conn):
    with pytest.raises(ValueError):
        report_settimana(conn, date(2026, 10, 20))


def test_elenco_dei_lunedi(conn):
    from portafoglio.report import elenco_report

    elenco = elenco_report(conn, date(2026, 10, 25), quanti=3)
    assert elenco == [{"lunedi": "2026-10-19", "pdf": False}, {"lunedi": "2026-10-12", "pdf": False},
                      {"lunedi": "2026-10-05", "pdf": False}]
    with conn:
        conn.execute("INSERT INTO report VALUES ('2026-10-12', 'x', 'C:/report.pdf')")
    assert elenco_report(conn, date(2026, 10, 25), quanti=3)[1]["pdf"] is True


def test_nome_del_negozio_come_nell_app():
    from portafoglio.report import nome_negozio

    assert nome_negozio("PAGAMENTO POS ESSELUNGA; MILANO") == "Esselunga"
    assert nome_negozio("PAGAMENTO POS TRENORD MILANO") == "Trenord"
    assert nome_negozio("Zalando · Felpa") == "Zalando · Felpa"
    assert nome_negozio("POS 4821 TABACCHI 23") == "Tabacchi"
    assert nome_negozio("12345") == "12345"
