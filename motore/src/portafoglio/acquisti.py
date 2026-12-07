"""Ordini letti dalle email: salvati senza doppioni e abbinati ai movimenti (per importo, data e negozio)."""

import hashlib
import json
from datetime import date, timedelta

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.ordini import OrdineGrezzo

GIORNI_DOPO = 10  # l'addebito arriva di solito tra il giorno dell'ordine e la spedizione


def salva_ordine(conn: sqlcipher.Connection, id_messaggio: str, casella: str, ordine: OrdineGrezzo, origine: str) -> bool:
    """True se l'ordine è nuovo. L'id è l'impronta del Message-ID: la stessa email letta due volte non si duplica."""
    chiave = hashlib.sha256(id_messaggio.strip().encode()).hexdigest()
    with conn:
        cursore = conn.execute(
            "INSERT OR IGNORE INTO ordini (id, casella, negozio, data, totale_cent, valuta, articoli, origine)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (chiave, casella, ordine.negozio, ordine.data, ordine.totale_cent, ordine.valuta,
             json.dumps(ordine.articoli, ensure_ascii=False), origine),
        )
    return cursore.rowcount == 1


def _parole(negozio: str) -> list[str]:
    return [p for p in negozio.casefold().replace(".", " ").split() if len(p) >= 3]


def abbina_ordini(conn: sqlcipher.Connection) -> int:
    """Abbina ogni ordine in euro non ancora abbinato a un'uscita dello stesso importo, da 0 a 10 giorni dopo l'ordine.

    Se i movimenti possibili sono più di uno vince quello che nomina il negozio, poi il più vicino nel tempo.
    """
    ordini = conn.execute(
        "SELECT id, negozio, data, totale_cent FROM ordini WHERE movimento IS NULL AND valuta = 'EUR' ORDER BY data, id"
    ).fetchall()
    fatti = 0
    with conn:
        for id_, negozio, giorno, totale in ordini:
            fine = (date.fromisoformat(giorno) + timedelta(days=GIORNI_DOPO)).isoformat()
            candidati = conn.execute(
                "SELECT impronta, data, descrizione FROM movimenti"
                " WHERE importo_cent = ? AND data BETWEEN ? AND ?"
                " AND impronta NOT IN (SELECT movimento FROM ordini WHERE movimento IS NOT NULL)",
                (-totale, giorno, fine),
            ).fetchall()
            if not candidati:
                continue
            parole = _parole(negozio)
            scelto = min(
                candidati,
                key=lambda c: (not any(p in c[2].casefold() for p in parole), c[1], c[0]),
            )
            conn.execute("UPDATE ordini SET movimento = ? WHERE id = ?", (scelto[0], id_))
            fatti += 1
    return fatti


def articoli_dei_movimenti(conn: sqlcipher.Connection) -> dict[str, list[str]]:
    """Per ogni movimento abbinato, gli articoli comprati."""
    return {
        movimento: json.loads(articoli)
        for movimento, articoli in conn.execute("SELECT movimento, articoli FROM ordini WHERE movimento IS NOT NULL")
    }
