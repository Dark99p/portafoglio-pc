import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from portafoglio.database import _SCHEMA_1, apri_database
from portafoglio.importazione import abbina_trasferimenti, importa_file

FILE = Path(__file__).parent / "file"
INTESTAZIONE = "Conto;IT00X0200800000000000004821\nData Registrazione;Data Valuta;Descrizione;Importo (EUR)\n"


def _db(cartella: Path):
    return apri_database(cartella / "p.db", "chiave-di-prova")


def test_secondo_import_non_duplica(tmp_path):
    conn = _db(tmp_path)
    primo = importa_file(conn, FILE / "unicredit.csv", "uc")
    assert primo.nuovi == primo.letti == 3
    secondo = importa_file(conn, FILE / "unicredit.csv", "uc")
    assert (secondo.nuovi, secondo.doppioni) == (0, 3)
    assert conn.execute("SELECT count(*) FROM movimenti").fetchone()[0] == 3


def test_due_caffe_uguali_restano_due(tmp_path):
    f = tmp_path / "uc.csv"
    f.write_text(INTESTAZIONE + "22/10/2026;22/10/2026;BAR CENTRALE;-1,20\n" * 2, encoding="utf-8")
    conn = _db(tmp_path)
    assert importa_file(conn, f, "uc").nuovi == 2


def test_righe_rotte_contate(tmp_path):
    f = tmp_path / "uc.csv"
    f.write_text(INTESTAZIONE + "22/10/2026;22/10/2026;OK;-1,00\nxx;yy;ROTTA;abc\n", encoding="utf-8")
    risultato = importa_file(_db(tmp_path), f, "uc")
    assert (risultato.nuovi, risultato.scartate) == (1, 1)


def test_categoria_dalle_regole(tmp_path):
    conn = _db(tmp_path)
    importa_file(conn, FILE / "unicredit.csv", "uc")
    righe = dict(conn.execute("SELECT descrizione, categoria FROM movimenti").fetchall())
    assert righe["PAGAMENTO POS ESSELUNGA; MILANO"] == "Spesa alimentare"
    assert righe["STIPENDIO OTTOBRE"] == "Entrate"


def test_ricarica_revolut_abbinata(tmp_path):
    conn = _db(tmp_path)
    importa_file(conn, FILE / "unicredit.csv", "uc")
    assert importa_file(conn, FILE / "revolut.csv", "rv").trasferimenti == 1
    assert abbina_trasferimenti(conn) == 0  # già abbinati: non si abbinano due volte
    categorie = conn.execute(
        "SELECT conto, categoria FROM movimenti WHERE abs(importo_cent) = 20000 ORDER BY conto"
    ).fetchall()
    assert [tuple(r) for r in categorie] == [("rv", "Trasferimento tra conti"), ("uc", "Trasferimento tra conti")]


def test_ricarica_senza_controparte(tmp_path):
    conn = _db(tmp_path)
    importa_file(conn, FILE / "revolut.csv", "rv")
    assert abbina_trasferimenti(conn) == 0
    assert conn.execute("SELECT categoria FROM movimenti WHERE importo_cent = 20000").fetchone()[0] is None


def test_migrazione_da_v1(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'chiave-di-prova'")
    vecchio.executescript(_SCHEMA_1 + "PRAGMA user_version = 1;")
    vecchio.close()
    conn = _db(tmp_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    colonne = [r[1] for r in conn.execute("PRAGMA table_info(movimenti)").fetchall()]
    assert "nota" in colonne


@settings(max_examples=40, deadline=None)
@given(st.lists(st.tuples(st.integers(1, 28), st.integers(-10**7, 10**7)), max_size=30))
def test_nessun_centesimo_perso(righe):
    with tempfile.TemporaryDirectory() as cartella:
        f = Path(cartella) / "uc.csv"
        corpo = "".join(f"{g:02d}/10/2026;{g:02d}/10/2026;MOVIMENTO {i};{c / 100:.2f}\n".replace(".", ",") for i, (g, c) in enumerate(righe))
        f.write_text(INTESTAZIONE + corpo, encoding="utf-8")
        conn = _db(Path(cartella))
        importa_file(conn, f, "uc")
        totale = conn.execute("SELECT coalesce(sum(importo_cent), 0) FROM movimenti").fetchone()[0]
        conn.close()
        assert totale == sum(c for _, c in righe)


def test_spostamento_verso_un_risparmio_senza_parola_indizio(tmp_path):
    conn = _db(tmp_path)
    with conn:
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('rv', 'Revolut', 'x', '#7c3aed', '2026-01-01')")
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale, risparmio)"
                     " VALUES ('em', 'Revolut', 'x', '#2563eb', '2026-01-01', 1)")
        conn.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il) VALUES (?, ?, ?, ?, ?, 'banca', 'x')",
            [("1", "rv", "2026-10-20", "To EUR Emergenze", -10000), ("2", "em", "2026-10-20", "From EUR", 10000),
             ("3", "rv", "2026-10-21", "Pizzeria", -2500), ("4", "uc", "2026-10-21", "Rimborso", 2500)],
        )
    assert abbina_trasferimenti(conn) == 1
    categorie = dict(conn.execute("SELECT impronta, categoria FROM movimenti").fetchall())
    assert categorie["1"] == categorie["2"] == "Trasferimento tra conti"
    assert categorie["3"] is None  # due conti di spesa senza parola indizio: non è un trasferimento


def test_abbinare_i_trasferimenti_resta_veloce_con_anni_di_movimenti(tmp_path):
    # revisione 1/11: confrontava ogni uscita con ogni movimento (tempo quadratico), e gira a ogni aggiornamento
    import time

    from portafoglio.database import apri_database
    from portafoglio.importazione import abbina_trasferimenti

    conn = apri_database(tmp_path / "p.db", "k")
    with conn:
        for c, colore in (("a", "#000000"), ("b", "#111111")):
            conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES (?, 'B', 'x', ?, '2020-01-01')", (c, colore))
        conn.executemany(
            "INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il) VALUES (?, ?, ?, 'spesa', ?, 'file', 'x')",
            [(f"m{i}", "ab"[i % 2], f"202{i % 5}-0{1 + i % 9}-1{i % 10}", -(i + 1)) for i in range(15_000)],
        )
        conn.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il)"
                     " VALUES ('e', 'a', '2021-02-11', 'Ricarica da Revolut', 2, 'file', 'x')")
    inizio = time.perf_counter()
    assert abbina_trasferimenti(conn) == 1
    assert time.perf_counter() - inizio < 3
