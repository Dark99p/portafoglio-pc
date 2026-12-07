import sqlite3

import pytest

from portafoglio.database import VERSIONE_SCHEMA, ChiaveErrata, apri_database

MOVIMENTO = ("abc123", "uc", "2026-10-22", "ESSELUNGA", -3460, "Spesa alimentare", "file", "2026-10-24T10:00:00")


def _inserisci(conn, riga=MOVIMENTO):
    conn.execute(
        "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        riga,
    )
    conn.commit()


def test_scrive_e_rilegge(tmp_path):
    conn = apri_database(tmp_path / "p.db", "chiave-di-prova")
    _inserisci(conn)
    colonne = "impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il"
    assert tuple(conn.execute(f"SELECT {colonne} FROM movimenti").fetchone()) == MOVIMENTO


def test_chiave_sbagliata(tmp_path):
    apri_database(tmp_path / "p.db", "giusta").close()
    with pytest.raises(ChiaveErrata):
        apri_database(tmp_path / "p.db", "sbagliata")


def test_file_cifrato_su_disco(tmp_path):
    conn = apri_database(tmp_path / "p.db", "chiave-di-prova")
    _inserisci(conn)
    conn.close()
    assert (tmp_path / "p.db").read_bytes()[:16] != b"SQLite format 3\x00"
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(tmp_path / "p.db").execute("SELECT * FROM movimenti").fetchall()


def test_schema_non_duplicato(tmp_path):
    apri_database(tmp_path / "p.db", "k").close()
    conn = apri_database(tmp_path / "p.db", "k")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == VERSIONE_SCHEMA == 9


def test_importo_solo_intero(tmp_path):
    conn = apri_database(tmp_path / "p.db", "k")
    with pytest.raises(Exception, match="CHECK"):
        _inserisci(conn, MOVIMENTO[:4] + (1.5,) + MOVIMENTO[5:])


def test_migrazione_a_v3_conserva_i_movimenti(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    from portafoglio.database import _SCHEMA_1, _SCHEMA_2

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'k'")
    vecchio.executescript(_SCHEMA_1 + _SCHEMA_2 + "PRAGMA user_version = 2;")
    vecchio.execute(
        "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il)"
        " VALUES ('x', 'uc', '2026-10-01', 'AFFITTO', -42000, 'Casa e bollette', 'file', '2026-10-24')"
    )
    vecchio.commit()
    vecchio.close()
    conn = apri_database(tmp_path / "p.db", "k")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == VERSIONE_SCHEMA
    assert conn.execute("SELECT importo_cent, categoria_manuale FROM movimenti").fetchone() == (-42000, 0)


def test_categorie_e_regole_predefinite(tmp_path):
    conn = apri_database(tmp_path / "p.db", "k")
    categorie = conn.execute("SELECT nome, colore FROM categorie").fetchall()
    assert len(categorie) == 9
    assert len({c[1] for c in categorie}) == 9
    assert ("Spesa alimentare", "#eb6834") in [tuple(c) for c in categorie]
    assert conn.execute("SELECT count(*) FROM regole").fetchone()[0] >= 20
    with pytest.raises(Exception, match="UNIQUE"):
        conn.execute("INSERT INTO categorie (nome, colore) VALUES ('Doppione', '#eb6834')")


def test_connessione_usabile_da_un_altro_thread(tmp_path):
    """FastAPI apre la connessione in un thread e la usa nell'endpoint in un altro (una richiesta alla volta)."""
    import threading

    conn = apri_database(tmp_path / "p.db", "k")
    errori = []

    def usa():
        try:
            conn.execute("SELECT count(*) FROM movimenti").fetchone()
        except Exception as errore:  # noqa: BLE001
            errori.append(errore)

    t = threading.Thread(target=usa)
    t.start()
    t.join()
    assert errori == []
