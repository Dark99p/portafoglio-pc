"""Casi d'uso senza FastAPI: le regole dell'app si provano con il solo database."""

import pytest

from portafoglio.casi_uso import categorie, conti, movimenti, regole_utente
from portafoglio.casi_uso.errori import Conflitto, NonTrovato, NonValido
from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo


@pytest.fixture
def conn(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    return apri_database(tmp_path / "s.db", "k")


def test_categoria_nuova_con_parole_prima_delle_regole_esistenti(conn):
    esito = categorie.crea_categoria(conn, "  Tabacchi   e giornali ", "#ABCDEF", ["TABACCHI", " "])
    assert esito["nome"] == "Tabacchi e giornali" and esito["spostati"] >= 1
    prima = regole_utente.elenco_regole(conn)[0]
    assert (prima["testo"], prima["categoria"]) == ("TABACCHI", "Tabacchi e giornali")
    assert next(c for c in categorie.elenco_categorie(conn) if c["nome"] == "Tabacchi e giornali")["colore"] == "#abcdef"


@pytest.mark.parametrize(("nome", "colore", "errore"), [
    ("spesa alimentare", "#123456", 'Esiste già una categoria "spesa alimentare".'),
    ("Viaggi", "#64748b", "Questo colore è già di un'altra categoria."),  # riservato a "Da controllare"
    ("Viaggi", "#EB6834", "Questo colore è già di un'altra categoria."),
])
def test_categoria_nuova_rifiutata(conn, nome, colore, errore):
    with pytest.raises(Conflitto, match=errore):
        categorie.crea_categoria(conn, nome, colore, [])


def test_colore_ed_eliminazione_delle_categorie(conn):
    with pytest.raises(NonTrovato, match="Categoria inesistente."):
        categorie.cambia_colore_categoria(conn, "Inesistente", "#123456")
    with pytest.raises(Conflitto):
        categorie.cambia_colore_categoria(conn, "Altro", "#64748b")
    with pytest.raises(Conflitto, match="Le categorie di partenza non si possono eliminare."):
        categorie.elimina_categoria(conn, "Altro")
    categorie.crea_categoria(conn, "Viaggi", "#abcdee", ["TRENITALIA"])
    categorie.elimina_categoria(conn, "Viaggi")
    assert all(r["categoria"] != "Viaggi" for r in regole_utente.elenco_regole(conn))


def test_regole(conn):
    with pytest.raises(NonValido, match="Scrivi il testo della regola."):
        regole_utente.aggiungi_regola(conn, "   ", "Altro")
    with pytest.raises(NonValido, match="Categoria inesistente."):
        regole_utente.aggiungi_regola(conn, "PIADINERIA", "Boh")
    fatta = regole_utente.aggiungi_regola(conn, "  PIADINERIA ", "Ristoranti e bar")
    assert fatta["applicata_a"] >= 1
    regole_utente.elimina_regola(conn, fatta["id"])
    regole_utente.elimina_regola(conn, 999_999)  # non è un errore


def test_categoria_di_un_movimento(conn):
    with pytest.raises(NonTrovato, match="Movimento inesistente."):
        movimenti.cambia_categoria_movimento(conn, "inesistente", "Altro", False)
    impronta = conn.execute("SELECT impronta FROM movimenti WHERE descrizione LIKE '%TABACCHI%' LIMIT 1").fetchone()[0]
    with pytest.raises(NonValido, match="Categoria inesistente."):
        movimenti.cambia_categoria_movimento(conn, impronta, "Boh", False)
    esito = movimenti.cambia_categoria_movimento(conn, impronta, "Altro", True)
    assert esito["regola"] == "TABACCHI" and esito["aggiornati"] >= 2
    assert movimenti.cambia_categoria_movimento(conn, impronta, None, False) == {"aggiornati": 1, "regola": None}


def test_conti(conn):
    with pytest.raises(NonTrovato, match="Conto inesistente."):
        conti.cambia_conto(conn, "inesistente", nome="x")
    with pytest.raises(Conflitto, match="Questo colore è già di un altro conto."):
        conti.cambia_conto(conn, "uc", colore="#7c3aed")
    conti.cambia_conto(conn, "rv", risparmio=True)
    assert conn.execute("SELECT risparmio FROM conti WHERE id = 'rv'").fetchone() == (1,)


def test_i_casi_d_uso_non_dipendono_dal_web():
    """Regola di dipendenza: il cuore non importa FastAPI, Pydantic, Starlette né il modulo web."""
    import ast
    from pathlib import Path

    cartella = Path(categorie.__file__).parent
    for file in cartella.glob("*.py"):
        albero = ast.parse(file.read_text(encoding="utf-8"))
        moduli = {n.module or "" for n in ast.walk(albero) if isinstance(n, ast.ImportFrom)}
        moduli |= {a.name for n in ast.walk(albero) if isinstance(n, ast.Import) for a in n.names}
        vietati = {m for m in moduli if m.split(".")[0] in ("fastapi", "pydantic", "starlette", "uvicorn") or m == "portafoglio.web"}
        assert not vietati, f"{file.name} importa {vietati}"
