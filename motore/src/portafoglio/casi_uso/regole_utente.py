"""Regole scritte dall'utente: "se la descrizione contiene X, allora la categoria è Y"."""

from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.casi_uso.categorie import categoria_esiste
from portafoglio.casi_uso.errori import NonValido
from portafoglio.importazione import applica_regole


def elenco_regole(conn: sqlcipher.Connection) -> list[dict[str, Any]]:
    righe = conn.execute("SELECT id, testo, categoria, origine FROM regole ORDER BY id").fetchall()
    return [dict(zip(("id", "testo", "categoria", "origine"), r, strict=True)) for r in righe]


def aggiungi_regola(conn: sqlcipher.Connection, testo: str, categoria: str) -> dict[str, Any]:
    """Aggiunge la regola e la applica subito ai movimenti da controllare; rende l'id e quanti ne ha sistemati."""
    testo = " ".join(testo.split())
    if not testo:
        raise NonValido("Scrivi il testo della regola.")
    if not categoria_esiste(conn, categoria):
        raise NonValido("Categoria inesistente.")
    with conn:
        cursore = conn.execute("INSERT INTO regole (testo, categoria, origine) VALUES (?, ?, 'creata da te')", (testo, categoria))
    return {"id": cursore.lastrowid, "applicata_a": applica_regole(conn)}


def elimina_regola(conn: sqlcipher.Connection, id_regola: int) -> None:
    """Togliere una regola che non c'è non è un errore."""
    with conn:
        conn.execute("DELETE FROM regole WHERE id = ?", (id_regola,))
