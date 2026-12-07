"""Database SQLite cifrato con SQLCipher."""

from pathlib import Path

from sqlcipher3 import dbapi2 as sqlcipher

VERSIONE_SCHEMA = 9

_SCHEMA_1 = """
CREATE TABLE movimenti (
    impronta     TEXT PRIMARY KEY,
    conto        TEXT NOT NULL,
    data         TEXT NOT NULL,
    descrizione  TEXT NOT NULL,
    importo_cent INTEGER NOT NULL CHECK (typeof(importo_cent) = 'integer'),
    categoria    TEXT,
    origine      TEXT NOT NULL CHECK (origine IN ('file', 'banca', 'manuale')),
    creato_il    TEXT NOT NULL
);
"""

_SCHEMA_2 = """
ALTER TABLE movimenti ADD COLUMN nota TEXT NOT NULL DEFAULT '';
CREATE INDEX movimenti_conto_data ON movimenti (conto, data);
"""

_SCHEMA_3 = """
CREATE TABLE conti (
    id                  TEXT PRIMARY KEY,
    banca               TEXT NOT NULL,
    nome                TEXT NOT NULL DEFAULT '',
    tipo                TEXT NOT NULL,
    colore              TEXT NOT NULL UNIQUE,
    saldo_iniziale_cent INTEGER NOT NULL DEFAULT 0 CHECK (typeof(saldo_iniziale_cent) = 'integer'),
    data_saldo_iniziale TEXT NOT NULL
);
CREATE TABLE categorie (
    nome   TEXT PRIMARY KEY,
    colore TEXT NOT NULL UNIQUE
);
CREATE TABLE regole (
    id        INTEGER PRIMARY KEY,
    testo     TEXT NOT NULL,
    categoria TEXT NOT NULL REFERENCES categorie (nome),
    origine   TEXT NOT NULL DEFAULT 'predefinita'
);
ALTER TABLE movimenti ADD COLUMN categoria_manuale INTEGER NOT NULL DEFAULT 0;
"""

# Fase 6: collegamenti con le banche tramite Enable Banking (sessione = consenso di 180 giorni).
_SCHEMA_4 = """
CREATE TABLE sessioni_banca (
    id          TEXT PRIMARY KEY,
    banca       TEXT NOT NULL,
    paese       TEXT NOT NULL,
    valido_fino TEXT NOT NULL,
    creata_il   TEXT NOT NULL
);
CREATE TABLE conti_banca (
    uid      TEXT PRIMARY KEY,
    conto    TEXT NOT NULL REFERENCES conti (id),
    sessione TEXT NOT NULL REFERENCES sessioni_banca (id) ON DELETE CASCADE
);
"""

# Fase 7: conti riconosciuti da un'impronta stabile (gli uid cambiano a ogni consenso), conti "risparmio",
# registro degli aggiornamenti, report fatti, impostazioni interne (chiave della cassetta notturna).
_SCHEMA_5 = """
CREATE TABLE conti_banca_5 (
    conto    TEXT PRIMARY KEY REFERENCES conti (id),
    impronta TEXT NOT NULL UNIQUE,
    uid      TEXT NOT NULL,
    sessione TEXT
);
INSERT INTO conti_banca_5 (conto, impronta, uid, sessione) SELECT conto, 'uid:' || uid, uid, sessione FROM conti_banca;
DROP TABLE conti_banca;
ALTER TABLE conti_banca_5 RENAME TO conti_banca;
ALTER TABLE conti ADD COLUMN risparmio INTEGER NOT NULL DEFAULT 0;
CREATE TABLE aggiornamenti (
    id        INTEGER PRIMARY KEY,
    inizio    TEXT NOT NULL,
    fine      TEXT NOT NULL,
    esito     TEXT NOT NULL,
    nuovi     INTEGER NOT NULL DEFAULT 0,
    messaggio TEXT NOT NULL DEFAULT ''
);
CREATE TABLE report (
    lunedi       TEXT PRIMARY KEY,
    creato_il    TEXT NOT NULL,
    percorso_pdf TEXT NOT NULL DEFAULT ''
);
CREATE TABLE impostazioni (
    chiave TEXT PRIMARY KEY,
    valore BLOB NOT NULL
);
"""

# Fase 8: caselle email (password per le app, solo qui dentro, cifrate col database) e ordini letti dalle email.
_SCHEMA_6 = """
CREATE TABLE caselle_email (
    id             INTEGER PRIMARY KEY,
    indirizzo      TEXT NOT NULL UNIQUE,
    server         TEXT NOT NULL,
    porta          INTEGER NOT NULL DEFAULT 993,
    utente         TEXT NOT NULL,
    password       BLOB NOT NULL,
    ultima_lettura TEXT,
    esito          TEXT NOT NULL DEFAULT ''
);
CREATE TABLE ordini (
    id          TEXT PRIMARY KEY,
    casella     TEXT NOT NULL,
    negozio     TEXT NOT NULL,
    data        TEXT NOT NULL,
    totale_cent INTEGER NOT NULL CHECK (typeof(totale_cent) = 'integer'),
    valuta      TEXT NOT NULL DEFAULT 'EUR',
    articoli    TEXT NOT NULL DEFAULT '[]',
    origine     TEXT NOT NULL CHECK (origine IN ('schema', 'modello', 'prova')),
    movimento   TEXT UNIQUE REFERENCES movimenti (impronta)
);
"""

# Revolut manda spesso lo stesso testo come nome e come causale: "Bar X · Bar X" diventa "Bar X" (solo la descrizione:
# l'impronta resta quella calcolata sul testo intero, così riscaricando non nascono doppioni).
_SCHEMA_7 = """
UPDATE movimenti SET descrizione = substr(descrizione, 1, instr(descrizione, ' · ') - 1)
WHERE origine = 'banca' AND instr(descrizione, ' · ') > 0
  AND substr(descrizione, 1, instr(descrizione, ' · ') - 1) = substr(descrizione, instr(descrizione, ' · ') + 3)
"""

# App Android (fase A8): le modifiche arrivate dal telefono già applicate, una volta sola (il numero unico è del telefono).
_SCHEMA_9 = """
CREATE TABLE telefono_applicate (
    id        TEXT PRIMARY KEY,
    quando    TEXT NOT NULL,
    esito     TEXT NOT NULL
);
"""

_MIGRAZIONI = {1: _SCHEMA_1, 2: _SCHEMA_2, 3: _SCHEMA_3, 4: _SCHEMA_4, 5: _SCHEMA_5, 6: _SCHEMA_6, 7: _SCHEMA_7, 8: "", 9: _SCHEMA_9}  # 8: in Python, vedi _pulisci_descrizioni


def _pulisci_descrizioni(conn: sqlcipher.Connection) -> None:
    """v8: come la v7, ma con lo stesso confronto dei movimenti nuovi (maiuscole e spazi non contano)."""
    from portafoglio.enable_banking import descrizione_leggibile

    righe = conn.execute("SELECT impronta, descrizione FROM movimenti WHERE origine = 'banca' AND instr(descrizione, ' · ') > 0")
    for impronta, descrizione in righe.fetchall():
        pulita = descrizione_leggibile(descrizione)
        if pulita != descrizione:
            conn.execute("UPDATE movimenti SET descrizione = ? WHERE impronta = ?", (pulita, impronta))


def _semina_v3(conn: sqlcipher.Connection) -> None:
    from portafoglio.regole import COLORI_CATEGORIE, REGOLE_PREDEFINITE

    conn.executemany("INSERT INTO categorie (nome, colore) VALUES (?, ?)", COLORI_CATEGORIE.items())
    conn.executemany(
        "INSERT INTO regole (testo, categoria) VALUES (?, ?)", [(r.testo, r.categoria) for r in REGOLE_PREDEFINITE]
    )


class ChiaveErrata(Exception):
    """La chiave non apre questo database."""


def pragma_chiave(chiave: str | bytes) -> str:
    """32 byte grezzi: SQLCipher salta la derivazione. Testo (solo sviluppo): con gli apici raddoppiati."""
    if isinstance(chiave, bytes):
        return f"PRAGMA key = \"x'{chiave.hex()}'\""
    return "PRAGMA key = '{}'".format(chiave.replace("'", "''"))


def apri_database(percorso: Path, chiave: str | bytes) -> sqlcipher.Connection:
    """Apre (o crea) il database cifrato e porta lo schema all'ultima versione.

    chiave: testo (frase, solo per il database di sviluppo) oppure 32 byte grezzi (la chiave dati della cassaforte).
    """
    # una connessione per richiesta: FastAPI la apre e la usa in thread diversi, mai in contemporanea
    conn = sqlcipher.connect(str(percorso), check_same_thread=False)
    conn.execute(pragma_chiave(chiave))
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlcipher.DatabaseError as errore:
        conn.close()
        raise ChiaveErrata("La chiave non apre il database.") from errore
    versione = conn.execute("PRAGMA user_version").fetchone()[0]
    for numero in range(versione + 1, VERSIONE_SCHEMA + 1):
        _migra(conn, numero)
    return conn


def _migra(conn: sqlcipher.Connection, numero: int) -> None:
    """Una migrazione in una sola transazione: o tutta o niente."""
    precedente = conn.isolation_level
    conn.isolation_level = None  # transazione gestita a mano
    try:
        conn.execute("BEGIN")
        for istruzione in _MIGRAZIONI[numero].split(";"):
            if istruzione.strip():
                conn.execute(istruzione)
        if numero == 3:
            _semina_v3(conn)
        if numero == 8:
            _pulisci_descrizioni(conn)
        conn.execute(f"PRAGMA user_version = {numero}")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.isolation_level = precedente
