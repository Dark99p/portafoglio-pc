import pytest

from portafoglio.database import apri_database
from portafoglio.esportazioni import PARTI, mesi_disponibili, raccogli
from portafoglio.servizi import riepilogo_mese
from portafoglio.sviluppo import crea_database_di_sviluppo


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    cartella = tmp_path_factory.mktemp("esp")
    crea_database_di_sviluppo(cartella / "s.db", "k")
    return apri_database(cartella / "s.db", "k")


def test_mesi_disponibili(conn):
    assert mesi_disponibili(conn) == ["2026-10", "2026-09", "2026-08"]


def test_raccolta_di_due_mesi_con_tutte_le_parti(conn):
    dati = raccogli(conn, ["2026-10", "2026-09"], set(PARTI))
    assert [m["mese"] for m in dati["mesi"]] == ["2026-09", "2026-10"]  # in ordine di tempo
    ottobre = dati["mesi"][1]
    r = riepilogo_mese(conn, 2026, 10)
    assert (ottobre["nome"], ottobre["entrate"], ottobre["uscite"]) == ("Ottobre 2026", r["entrate"], r["uscite"])
    assert sum(c["uscite"] for c in ottobre["per_categoria"]) == r["uscite"]
    assert sum(s["uscite"] for s in ottobre["per_settimana"]) == r["uscite"]
    movimento = next(m for m in ottobre["movimenti"] if m["articoli"])
    assert set(movimento) == {"data", "conto", "descrizione", "articoli", "categoria", "importo"}
    assert all(m["data"].startswith("2026-10") for m in ottobre["movimenti"])
    assert any(m["categoria"] == "Trasferimento tra conti" for m in ottobre["movimenti"])  # i movimenti ci sono tutti
    assert dati["acquisti"] and all(a["data"][:7] in ("2026-09", "2026-10") for a in dati["acquisti"])
    assert {"Spesa alimentare", "Entrate"} <= {c["nome"] for c in dati["categorie"]}
    assert any("Esselunga" in c["regole"] for c in dati["categorie"])


def test_solo_le_parti_scelte(conn):
    dati = raccogli(conn, ["2026-10"], {"movimenti"})
    assert dati["acquisti"] == [] and dati["categorie"] == [] and dati["mesi"][0]["movimenti"]
    assert raccogli(conn, ["2026-10"], {"riepilogo"})["mesi"][0]["movimenti"] == []


def test_richieste_non_valide(conn):
    with pytest.raises(ValueError, match="almeno un mese"):
        raccogli(conn, [], {"movimenti"})
    with pytest.raises(ValueError, match="almeno una cosa"):
        raccogli(conn, ["2026-10"], set())
    with pytest.raises(ValueError):
        raccogli(conn, ["2026-13"], {"movimenti"})
    with pytest.raises(ValueError):
        raccogli(conn, ["2026-10"], {"segreti"})
