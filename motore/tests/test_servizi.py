from datetime import date

import pytest

from portafoglio.database import apri_database
from portafoglio.servizi import (
    anni_con_movimenti,
    conti,
    movimenti,
    riepilogo_mese,
    saldi_mensili,
    settimane_del_mese,
)


@pytest.fixture
def conn(tmp_path):
    c = apri_database(tmp_path / "s.db", "k")
    with c:
        c.executemany(
            "INSERT INTO conti (id, banca, tipo, colore, saldo_iniziale_cent, data_saldo_iniziale) VALUES (?, ?, ?, ?, ?, '2026-07-31')",
            [("uc", "UniCredit", "Conto corrente", "#0d9488", 100000), ("rv", "Revolut", "Conto personale", "#7c3aed", 5000)],
        )
        righe = [
            ("a", "uc", "2026-10-01", "AFFITTO", -42000, "Casa e bollette"),
            ("b", "uc", "2026-10-10", "STIPENDIO", 95000, "Entrate"),
            ("c", "uc", "2026-10-16", "BONIFICO A FAVORE DI REVOLUT", -20000, "Trasferimento tra conti"),
            ("d", "uc", "2026-10-17", "TABACCHI", -500, None),
            ("e", "uc", "2026-09-05", "ESSELUNGA", -3000, "Spesa alimentare"),
        ]
        c.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
            " VALUES (?, ?, ?, ?, ?, ?, 'file', '2026-10-24')",
            righe,
        )
        c.execute(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
            " VALUES ('f', 'rv', '2026-10-16', 'Top-up', 20000, 'Trasferimento tra conti', 'file', '2026-10-24')"
        )
    return c


def test_settimane_come_nel_calendario():
    ottobre = [(s.inizio.day, s.fine.day) for s in settimane_del_mese(2026, 10)]
    assert ottobre == [(1, 4), (5, 11), (12, 18), (19, 25), (26, 31)]
    settembre = [(s.inizio.day, s.fine.day) for s in settimane_del_mese(2026, 9)]
    assert settembre == [(1, 6), (7, 13), (14, 20), (21, 27), (28, 30)]


def test_trasferimenti_fuori_dai_totali(conn):
    r = riepilogo_mese(conn, 2026, 10)
    assert (r["entrate"], r["uscite"], r["differenza"], r["movimenti"]) == (95000, 42500, 52500, 3)


def test_categorie_ordinate_con_da_controllare(conn):
    r = riepilogo_mese(conn, 2026, 10)
    assert [(c["categoria"], c["uscite"]) for c in r["per_categoria"]] == [("Casa e bollette", 42000), ("Da controllare", 500)]
    assert r["per_categoria"][0]["colore"] == "#2a78d6"
    assert r["per_categoria"][1]["colore"] == "#64748b"  # riservato, distinto dagli arancioni


def test_settimane_per_conto_anche_vuote(conn):
    r = riepilogo_mese(conn, 2026, 10)
    assert r["per_settimana"][0]["per_conto"] == {"uc": 42000, "rv": 0}
    assert r["per_settimana"][2]["per_conto"] == {"uc": 500, "rv": 0}


def test_cumulato(conn):
    r = riepilogo_mese(conn, 2026, 10)
    assert len(r["cumulato"]) == 31
    assert r["cumulato"][0] == {"giorno": 1, "uscite": 42000}
    assert r["cumulato"][-1]["uscite"] == 42500


def test_mese_vuoto(conn):
    r = riepilogo_mese(conn, 2026, 11)
    assert (r["entrate"], r["uscite"], r["differenza"], r["movimenti"]) == (0, 0, 0, 0)
    assert r["per_categoria"] == []
    assert all(sum(s["per_conto"].values()) == 0 for s in r["per_settimana"])


def test_filtro_conto(conn):
    r = riepilogo_mese(conn, 2026, 10, conto="rv")
    assert (r["entrate"], r["uscite"]) == (0, 0)
    assert r["per_settimana"][0]["per_conto"] == {"rv": 0}


def test_saldi(conn):
    saldi = saldi_mensili(conn, date(2026, 10, 23), mesi=3)
    assert [s["mese"] for s in saldi] == ["2026-08", "2026-09", "2026-10"]
    assert saldi[1]["per_conto"] == {"uc": 97000, "rv": 5000}
    assert saldi[2]["per_conto"] == {"uc": 129500, "rv": 25000}
    assert saldi[2]["totale"] == 154500


def test_conti_con_saldo(conn):
    elenco = conti(conn, date(2026, 10, 23))
    assert [(c["id"], c["nome"], c["saldo"]) for c in elenco] == [("uc", "UniCredit", 129500), ("rv", "Revolut", 25000)]


def test_movimenti_filtri(conn):
    tutti = movimenti(conn, 2026, 10)
    assert [m["impronta"] for m in tutti] == ["d", "c", "f", "b", "a"]
    assert [m["impronta"] for m in movimenti(conn, 2026, 10, categoria="Da controllare")] == ["d"]
    assert [m["impronta"] for m in movimenti(conn, 2026, 10, testo="stipendio")] == ["b"]
    assert [m["impronta"] for m in movimenti(conn, 2026, 10, settimana_inizio=date(2026, 10, 12))] == ["d", "c", "f"]
    assert [m["impronta"] for m in movimenti(conn, 2026, 10, conto="rv")] == ["f"]


def test_i_risparmi_non_entrano_nei_grafici_delle_spese(conn):
    with conn:
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, saldo_iniziale_cent, data_saldo_iniziale, risparmio)"
                     " VALUES ('em', 'Revolut', 'x', '#2563eb', 50000, '2026-07-31', 1)")
        conn.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
                     " VALUES ('z', 'em', '2026-10-05', 'Commissione', -100, NULL, 'banca', 'x')")
    r = riepilogo_mese(conn, 2026, 10)
    assert all("em" not in s["per_conto"] for s in r["per_settimana"])
    assert r["uscite"] == 42000 + 500  # la commissione del risparmio non è una spesa del mese
    assert "em" in saldi_mensili(conn, date(2026, 10, 23))[-1]["per_conto"]  # ma il saldo conta
    assert riepilogo_mese(conn, 2026, 10, conto="em")["uscite"] == 100  # scegliendolo apposta si vede


def test_movimenti_di_tutto_un_anno(conn):
    """Richiesta di Leonardo: "Tutti i mesi" di un anno."""
    with conn:
        conn.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
                     " VALUES ('vecchio', 'uc', '2025-12-31', 'CENONE', -5000, NULL, 'file', 'x')")
    del_2026 = [m["impronta"] for m in movimenti(conn, 2026)]
    assert "e" in del_2026 and "a" in del_2026 and "vecchio" not in del_2026
    assert [m["impronta"] for m in movimenti(conn, 2025)] == ["vecchio"]
    assert anni_con_movimenti(conn) == [2026, 2025]


def test_la_ricerca_tratta_percento_e_trattino_basso_come_lettere(conn):
    # revisione 1/11: «%» e «_» erano jolly di LIKE: cercando «_» si trovavano tutti i movimenti
    with conn:
        conn.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il)"
                     " VALUES ('sc', 'uc', '2026-10-05', 'SCONTO 50% NEGOZIO', -100, 'file', 'x')")
    assert [m["impronta"] for m in movimenti(conn, 2026, 10, None, None, "50%", None)] == ["sc"]
    assert movimenti(conn, 2026, 10, None, None, "_", None) == []
