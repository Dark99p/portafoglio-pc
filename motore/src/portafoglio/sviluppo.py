"""Database di SVILUPPO con i dati di prova inventati (mai dati veri).

Uso: imposta PORTAFOGLIO_CHIAVE e lancia `python -m portafoglio.sviluppo`.
Crea (o completa) cartella_dati()/sviluppo.db.
"""

import os
import sys
import tempfile
from pathlib import Path

from portafoglio.acquisti import abbina_ordini, salva_ordine
from portafoglio.cartelle import cartella_dati
from portafoglio.database import apri_database
from portafoglio.dati_di_prova import genera
from portafoglio.importazione import importa_file
from portafoglio.ordini import OrdineGrezzo

# Saldi della tavola al 23 ottobre 2026, in centesimi: i saldi iniziali si ricavano da questi.
SALDI_AL_23_OTTOBRE = {"uc": 164301, "rv": 38485}
CONTI = [
    ("uc", "UniCredit", "Conto corrente", "#0d9488"),
    ("rv", "Revolut", "Conto personale", "#7c3aed"),
]


# Articoli inventati per gli acquisti online dei dati di prova (fase 8: "cosa hai comprato").
_ARTICOLI_DI_PROVA = {
    "Zalando": [["Felpa con cappuccio"]],
    "PAYPAL *VINTED": [["Giacca di jeans usata"]],
    "Amazon": [["Cavo USB-C 1 metro"], ["Cuffie senza fili"], ["Libro di cucina"], ["Lampadina LED (x2)"]],
}


def _ordini_di_prova(conn) -> None:  # type: ignore[no-untyped-def]
    righe = conn.execute(
        "SELECT impronta, data, descrizione, importo_cent FROM movimenti WHERE descrizione IN (?, ?, ?) ORDER BY data, impronta",
        tuple(_ARTICOLI_DI_PROVA),
    ).fetchall()
    for i, (impronta, giorno, descrizione, importo) in enumerate(righe):
        scelte = _ARTICOLI_DI_PROVA[descrizione]
        negozio = "Vinted" if "VINTED" in descrizione else descrizione
        ordine = OrdineGrezzo(negozio, giorno, -importo, scelte[i % len(scelte)])
        salva_ordine(conn, f"<prova-{impronta}@esempio.example>", "dati-di-prova", ordine, "prova")
    abbina_ordini(conn)


def crea_database_di_sviluppo(percorso: Path, chiave: str) -> None:
    conn = apri_database(percorso, chiave)
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES (?, ?, ?, ?, '2026-07-31')",
            CONTI,
        )
    with tempfile.TemporaryDirectory() as cartella:
        uc, rv_csv, _ = genera(Path(cartella))
        importa_file(conn, uc, "uc", adesso="2026-10-24T03:00:00")
        importa_file(conn, rv_csv, "rv", adesso="2026-10-24T03:00:00")
    _ordini_di_prova(conn)
    with conn:
        for conto, saldo in SALDI_AL_23_OTTOBRE.items():
            somma = conn.execute("SELECT coalesce(sum(importo_cent), 0) FROM movimenti WHERE conto = ?", (conto,)).fetchone()[0]
            conn.execute("UPDATE conti SET saldo_iniziale_cent = ? WHERE id = ?", (saldo - somma, conto))
    conn.close()


if __name__ == "__main__":
    chiave = os.environ.get("PORTAFOGLIO_CHIAVE")
    if not chiave:
        sys.exit("Imposta prima la variabile PORTAFOGLIO_CHIAVE (solo per lo sviluppo).")
    destinazione = cartella_dati() / "sviluppo.db"
    crea_database_di_sviluppo(destinazione, chiave)
    print(f"Database di sviluppo pronto: {destinazione}")
