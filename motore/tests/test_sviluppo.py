from datetime import date

from portafoglio.database import apri_database
from portafoglio.sviluppo import SALDI_AL_23_OTTOBRE, crea_database_di_sviluppo


def test_database_di_sviluppo(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "chiave-di-prova")
    conn = apri_database(tmp_path / "s.db", "chiave-di-prova")
    conti = conn.execute("SELECT id, banca, colore FROM conti ORDER BY id").fetchall()
    assert [tuple(c) for c in conti] == [("rv", "Revolut", "#7c3aed"), ("uc", "UniCredit", "#0d9488")]
    assert conn.execute("SELECT count(*) FROM movimenti").fetchone()[0] > 70
    assert conn.execute("SELECT count(*) FROM movimenti WHERE categoria = 'Trasferimento tra conti'").fetchone()[0] == 6
    for conto, atteso in SALDI_AL_23_OTTOBRE.items():
        iniziale, data_iniziale = conn.execute(
            "SELECT saldo_iniziale_cent, data_saldo_iniziale FROM conti WHERE id = ?", (conto,)
        ).fetchone()
        somma = conn.execute("SELECT sum(importo_cent) FROM movimenti WHERE conto = ?", (conto,)).fetchone()[0]
        assert iniziale + somma == atteso
        assert data_iniziale < date(2026, 8, 1).isoformat()


def test_ricreare_non_duplica(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    conn = apri_database(tmp_path / "s.db", "k")
    assert conn.execute("SELECT count(*) FROM conti").fetchone()[0] == 2
