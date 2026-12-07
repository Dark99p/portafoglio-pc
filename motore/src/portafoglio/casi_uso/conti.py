"""Conti: nome, colore unico tra i conti, conto di risparmio (che cambia quali spostamenti sono trasferimenti)."""

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.casi_uso.errori import Conflitto, NonTrovato
from portafoglio.importazione import abbina_trasferimenti


def cambia_conto(conn: sqlcipher.Connection, conto: str, nome: str | None = None, colore: str | None = None,
                 risparmio: bool | None = None) -> None:
    if not conn.execute("SELECT 1 FROM conti WHERE id = ?", (conto,)).fetchone():
        raise NonTrovato("Conto inesistente.")
    if colore and conn.execute("SELECT 1 FROM conti WHERE colore = ? AND id != ?", (colore, conto)).fetchone():
        raise Conflitto("Questo colore è già di un altro conto.")
    with conn:
        if nome is not None:
            conn.execute("UPDATE conti SET nome = ? WHERE id = ?", (nome.strip(), conto))
        if colore:
            conn.execute("UPDATE conti SET colore = ? WHERE id = ?", (colore, conto))
        if risparmio is not None:
            conn.execute("UPDATE conti SET risparmio = ? WHERE id = ?", (int(risparmio), conto))
    if risparmio is not None:
        abbina_trasferimenti(conn)  # un risparmio cambia quali spostamenti contano come trasferimenti
