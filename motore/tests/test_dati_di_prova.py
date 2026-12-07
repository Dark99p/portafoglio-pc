import re

from portafoglio.database import apri_database
from portafoglio.dati_di_prova import genera
from portafoglio.importazione import importa_file
from portafoglio.lettori import leggi_file


def test_stesso_seme_stessi_file(tmp_path):
    a = genera(tmp_path / "a")
    b = genera(tmp_path / "b")
    assert [p.name for p in a] == ["unicredit-ago-ott-2026.csv", "revolut-ago-ott-2026.csv", "revolut-ago-ott-2026.xlsx"]
    for x, y in zip(a, b):
        if x.suffix == ".csv":
            assert x.read_bytes() == y.read_bytes()
        else:
            assert leggi_file(x) == leggi_file(y)


def test_xlsx_uguale_al_csv(tmp_path):
    _, rv_csv, rv_xlsx = genera(tmp_path)
    assert leggi_file(rv_csv) == leggi_file(rv_xlsx)


def test_importazione_completa(tmp_path):
    uc, rv_csv, _ = genera(tmp_path / "f")
    conn = apri_database(tmp_path / "p.db", "chiave-di-prova")
    importa_file(conn, uc, "uc")
    risultato = importa_file(conn, rv_csv, "rv")
    assert risultato.trasferimenti == 3  # ricariche del 16 agosto, settembre e ottobre
    da_controllare = [r[0] for r in conn.execute("SELECT descrizione FROM movimenti WHERE categoria IS NULL")]
    assert any("TABACCHI" in d for d in da_controllare)
    assert any("VINTED" in d for d in da_controllare)
    date = [r[0] for r in conn.execute("SELECT data FROM movimenti")]
    assert min(date) >= "2026-08-01" and max(date) <= "2026-10-23"


def test_iban_solo_finti(tmp_path):
    for percorso in genera(tmp_path):
        if percorso.suffix == ".csv":
            for iban in re.findall(r"\bIT\d{2}[A-Z]\d+", percorso.read_text(encoding="utf-8")):
                assert iban.startswith("IT00")
