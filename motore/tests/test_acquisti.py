import pytest

from portafoglio.acquisti import abbina_ordini, articoli_dei_movimenti, salva_ordine
from portafoglio.database import apri_database
from portafoglio.ordini import OrdineGrezzo


@pytest.fixture
def conn(tmp_path):
    c = apri_database(tmp_path / "a.db", "k")
    with c:
        c.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('rv', 'Revolut', 'x', '#7c3aed', '2026-01-01')")
        c.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
            " VALUES (?, 'rv', ?, ?, ?, NULL, 'banca', 'x')",
            [("m1", "2026-10-14", "ZALANDO SE", -5999), ("m2", "2026-10-20", "AMAZON EU", -914),
             ("m3", "2026-10-21", "Altro negozio", -914), ("m4", "2026-10-30", "Bar", -5999), ("m5", "2026-10-14", "Rimborso", 5999)],
        )
    return c


def test_salva_senza_doppioni(conn):
    ordine = OrdineGrezzo("Zalando", "2026-10-13", 5999, ["Felpa con cappuccio"])
    assert salva_ordine(conn, "<ordine-10101@zalando>", "prova@esempio.example", ordine, "schema") is True
    assert salva_ordine(conn, "<ordine-10101@zalando>", "prova@esempio.example", ordine, "schema") is False
    assert conn.execute("SELECT count(*) FROM ordini").fetchone()[0] == 1


def test_abbina_per_importo_data_e_nome_del_negozio(conn):
    salva_ordine(conn, "<z>", "c", OrdineGrezzo("Zalando", "2026-10-13", 5999, ["Felpa con cappuccio"]), "schema")
    salva_ordine(conn, "<a>", "c", OrdineGrezzo("Amazon", "2026-10-19", 914, ["Cavo USB-C"]), "modello")
    assert abbina_ordini(conn) == 2
    assert articoli_dei_movimenti(conn) == {"m1": ["Felpa con cappuccio"], "m2": ["Cavo USB-C"]}  # m2: c'è "Amazon"
    assert abbina_ordini(conn) == 0  # già fatti


def test_due_ordini_uguali_su_due_movimenti(conn):
    salva_ordine(conn, "<a1>", "c", OrdineGrezzo("Negozio", "2026-10-19", 914, ["Primo"]), "schema")
    salva_ordine(conn, "<a2>", "c", OrdineGrezzo("Negozio", "2026-10-19", 914, ["Secondo"]), "schema")
    assert abbina_ordini(conn) == 2
    assert set(articoli_dei_movimenti(conn)) == {"m2", "m3"}


def test_niente_abbinamento_se_non_torna(conn):
    salva_ordine(conn, "<x>", "c", OrdineGrezzo("Zalando", "2026-10-01", 5999, ["Troppo presto"]), "schema")  # m1 a 13 giorni
    salva_ordine(conn, "<y>", "c", OrdineGrezzo("Zalando", "2026-10-13", 6000, ["Importo diverso"]), "schema")
    salva_ordine(conn, "<u>", "c", OrdineGrezzo("Shop", "2026-10-13", 5999, ["In dollari"], "USD"), "schema")
    salva_ordine(conn, "<v>", "c", OrdineGrezzo("Shop", "2026-10-15", 5999, ["Dopo il movimento"]), "schema")
    assert abbina_ordini(conn) == 0


def test_migrazione_v6(tmp_path):
    conn = apri_database(tmp_path / "n.db", "k")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    colonne = {r[1] for r in conn.execute("PRAGMA table_info(caselle_email)")}
    assert {"indirizzo", "server", "porta", "password", "ultima_lettura", "esito"} <= colonne
