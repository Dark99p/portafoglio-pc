"""Categorie: nome e colore unici, colore di "Da controllare" riservato, quelle di partenza non si eliminano."""

from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.casi_uso.errori import Conflitto, NonTrovato, NonValido
from portafoglio.importazione import applica_regole
from portafoglio.regole import COLORI_CATEGORIE
from portafoglio.servizi import COLORE_DA_CONTROLLARE, TRASFERIMENTO

COLORE_OCCUPATO = "Questo colore è già di un'altra categoria."


def categoria_esiste(conn: sqlcipher.Connection, nome: str) -> bool:
    return conn.execute("SELECT 1 FROM categorie WHERE nome = ?", (nome,)).fetchone() is not None


def _pulito(testo: str) -> str:
    return " ".join(testo.split())


def elenco_categorie(conn: sqlcipher.Connection) -> list[dict[str, Any]]:
    righe = conn.execute("SELECT nome, colore FROM categorie ORDER BY nome COLLATE NOCASE").fetchall()
    return [{"nome": n, "colore": c, "predefinita": n in COLORI_CATEGORIE} for n, c in righe]


def crea_categoria(conn: sqlcipher.Connection, nome: str, colore: str, parole: list[str]) -> dict[str, Any]:
    """Crea la categoria e le sue regole; i movimenti non scelti a mano vengono ricontrollati. Rende quanti ne ha spostati."""
    nome = _pulito(nome)
    if conn.execute("SELECT 1 FROM categorie WHERE lower(nome) = lower(?)", (nome,)).fetchone():
        raise Conflitto(f'Esiste già una categoria "{nome}".')
    if colore.lower() == COLORE_DA_CONTROLLARE or conn.execute(
        "SELECT 1 FROM categorie WHERE lower(colore) = lower(?)", (colore,)
    ).fetchone():
        raise Conflitto(COLORE_OCCUPATO)
    with conn:
        conn.execute("INSERT INTO categorie (nome, colore) VALUES (?, ?)", (nome, colore.lower()))
        for parola in (_pulito(p) for p in parole):
            if parola:
                # le parole della categoria nuova vengono prima delle regole esistenti
                conn.execute(
                    "INSERT INTO regole (id, testo, categoria, origine) VALUES ((SELECT min(id) - 1 FROM regole), ?, ?, ?)",
                    (parola, nome, f"parola della categoria {nome}"),
                )
        # i movimenti non scelti a mano vengono ricontrollati con le nuove parole
        conn.execute("UPDATE movimenti SET categoria = NULL WHERE categoria_manuale = 0 AND categoria != ?", (TRASFERIMENTO,))
    return {"nome": nome, "spostati": applica_regole(conn)}


def cambia_colore_categoria(conn: sqlcipher.Connection, nome: str, colore: str) -> None:
    if not categoria_esiste(conn, nome):
        raise NonTrovato("Categoria inesistente.")
    if colore.lower() == COLORE_DA_CONTROLLARE or conn.execute(
        "SELECT 1 FROM categorie WHERE lower(colore) = lower(?) AND nome != ?", (colore, nome)
    ).fetchone():
        raise Conflitto(COLORE_OCCUPATO)
    with conn:
        conn.execute("UPDATE categorie SET colore = ? WHERE nome = ?", (colore.lower(), nome))


def elimina_categoria(conn: sqlcipher.Connection, nome: str) -> None:
    """Toglie la categoria e le sue regole; i suoi movimenti tornano da controllare (e le regole rimaste li riprovano)."""
    if nome in COLORI_CATEGORIE:
        raise Conflitto("Le categorie di partenza non si possono eliminare.")
    with conn:
        conn.execute("DELETE FROM regole WHERE categoria = ?", (nome,))
        conn.execute("UPDATE movimenti SET categoria = NULL, categoria_manuale = 0 WHERE categoria = ?", (nome,))
        conn.execute("DELETE FROM categorie WHERE nome = ?", (nome,))
    applica_regole(conn)


def rinomina_categoria(conn: sqlcipher.Connection, nome: str, nuovo: str) -> str:
    """Cambia il nome di una categoria creata dall'utente: movimenti e regole la seguono. Rende il nome nuovo.

    Le categorie di partenza no: il programma le riconosce dal nome (servono al telefono dalla fase A8).
    """
    nuovo = _pulito(nuovo)
    if not categoria_esiste(conn, nome):
        raise NonTrovato("Categoria inesistente.")
    if nome in COLORI_CATEGORIE:
        raise Conflitto("Le categorie di partenza si possono ricolorare, non rinominare.")
    if not nuovo:
        raise NonValido("Scrivi il nome della categoria.")
    if nuovo == nome:
        return nome
    if conn.execute("SELECT 1 FROM categorie WHERE lower(nome) = lower(?) AND nome != ?", (nuovo, nome)).fetchone():
        raise Conflitto(f'Esiste già una categoria "{nuovo}".')
    with conn:
        conn.execute("PRAGMA defer_foreign_keys = ON")  # le regole puntano al nome: si controllano alla fine
        conn.execute("UPDATE categorie SET nome = ? WHERE nome = ?", (nuovo, nome))
        conn.execute("UPDATE regole SET categoria = ? WHERE categoria = ?", (nuovo, nome))
        conn.execute("UPDATE movimenti SET categoria = ? WHERE categoria = ?", (nuovo, nome))
    return nuovo
