"""Movimenti: la categoria scelta a mano vince sulle regole; da un movimento si può creare una regola."""

from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.casi_uso.categorie import categoria_esiste
from portafoglio.casi_uso.errori import NonTrovato, NonValido
from portafoglio.importazione import applica_regole, parola_chiave


def cambia_categoria_movimento(conn: sqlcipher.Connection, impronta: str, categoria: str | None,
                               crea_regola: bool) -> dict[str, Any]:
    """None = torna "Da controllare". Con crea_regola, la parola del negozio diventa una regola per gli altri movimenti."""
    riga = conn.execute("SELECT descrizione FROM movimenti WHERE impronta = ?", (impronta,)).fetchone()
    if not riga:
        raise NonTrovato("Movimento inesistente.")
    if categoria is not None and not categoria_esiste(conn, categoria):
        raise NonValido("Categoria inesistente.")
    with conn:
        conn.execute(
            "UPDATE movimenti SET categoria = ?, categoria_manuale = ? WHERE impronta = ?",
            (categoria, int(categoria is not None), impronta),
        )
    regola = parola_chiave(riga[0]) if crea_regola and categoria else None
    if regola:
        with conn:
            conn.execute("INSERT INTO regole (testo, categoria, origine) VALUES (?, ?, 'da un movimento')", (regola, categoria))
    return {"aggiornati": 1 + (applica_regole(conn) if regola else 0), "regola": regola}
