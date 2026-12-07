"""Importazione dei file nel database: categorie, doppioni e trasferimenti tra i propri conti."""

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.lettori import MovimentoGrezzo, leggi_file_dettagli
from portafoglio.regole import Regola, categoria_per

TRASFERIMENTO = "Trasferimento tra conti"
# Un trasferimento si riconosce solo se almeno una delle due descrizioni lo suggerisce:
# evita di scambiare per trasferimento due spese qualsiasi dello stesso importo.
_INDIZI_TRASFERIMENTO = (
    "revolut", "unicredit", "buddy", "top-up", "topup", "ricarica", "bonifico", "giroconto", "trasferimento",
    "pocket", "salvadanaio", "vault", "savings", "risparmi",
)


@dataclass
class RisultatoImport:
    letti: int = 0
    nuovi: int = 0
    doppioni: int = 0
    scartate: int = 0
    trasferimenti: int = 0


def impronta(conto: str, m: MovimentoGrezzo, occorrenza: int) -> str:
    descrizione = " ".join(m.descrizione.casefold().split())
    chiave = f"{conto}|{m.data}|{m.importo_cent}|{descrizione}|{occorrenza}"
    return hashlib.sha256(chiave.encode("utf-8")).hexdigest()


def regole_salvate(conn: sqlcipher.Connection) -> list[Regola]:
    """Le regole del database, nell'ordine in cui sono state create (vince la prima)."""
    return [Regola(t, c) for t, c in conn.execute("SELECT testo, categoria FROM regole ORDER BY id")]


def applica_regole(conn: sqlcipher.Connection) -> int:
    """Dà una categoria ai movimenti "Da controllare" che ora una regola riconosce. Mai a quelli scelti a mano."""
    regole = regole_salvate(conn)
    righe = conn.execute(
        "SELECT impronta, descrizione FROM movimenti WHERE categoria IS NULL AND categoria_manuale = 0"
    ).fetchall()
    cambi = [(c, i) for i, d in righe if (c := categoria_per(d, regole))]
    with conn:
        conn.executemany("UPDATE movimenti SET categoria = ? WHERE impronta = ?", cambi)
    return len(cambi)


_PAROLE_GENERICHE = {"pos", "pagamento", "addebito", "diretto", "bonifico", "favore", "card", "payment", "carta", "acquisto", "presso", "paypal"}


def parola_chiave(descrizione: str) -> str | None:
    """La prima parola che identifica il negozio: "POS 4821 TABACCHI 23" -> "TABACCHI"."""
    for parola in descrizione.replace("*", " ").replace(";", " ").split():
        if len(parola) >= 3 and parola.isalpha() and parola.casefold() not in _PAROLE_GENERICHE:
            return parola
    return None


def importa_file(
    conn: sqlcipher.Connection,
    percorso: Path,
    conto: str,
    regole: Sequence[Regola] | None = None,
    adesso: str | None = None,
) -> RisultatoImport:
    regole = regole if regole is not None else regole_salvate(conn)
    letto = leggi_file_dettagli(percorso)
    risultato = RisultatoImport(letti=len(letto.movimenti), scartate=letto.scartate)
    creato_il = adesso or datetime.now().isoformat(timespec="seconds")
    viste: Counter[tuple[str, int, str]] = Counter()
    with conn:
        for m in letto.movimenti:
            chiave = (m.data, m.importo_cent, " ".join(m.descrizione.casefold().split()))
            viste[chiave] += 1
            cursore = conn.execute(
                "INSERT OR IGNORE INTO movimenti"
                " (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il, nota)"
                " VALUES (?, ?, ?, ?, ?, ?, 'file', ?, ?)",
                (impronta(conto, m, viste[chiave]), conto, m.data, m.descrizione, m.importo_cent,
                 categoria_per(m.descrizione, regole), creato_il, m.nota),
            )
            if cursore.rowcount == 1:
                risultato.nuovi += 1
            else:
                risultato.doppioni += 1
    risultato.trasferimenti = abbina_trasferimenti(conn)
    return risultato


def abbina_trasferimenti(conn: sqlcipher.Connection, giorni: int = 3) -> int:
    """Abbina un'uscita e un'entrata dello stesso importo su due conti diversi, a pochi giorni di distanza.

    Serve una parola indizio nelle descrizioni, tranne se uno dei due conti è di risparmio: lì ogni spostamento
    di pari importo è un trasferimento (i salvadanai non fanno acquisti).
    """
    risparmi = {r[0] for r in conn.execute("SELECT id FROM conti WHERE risparmio = 1")}
    righe = conn.execute(
        "SELECT impronta, conto, data, descrizione, importo_cent FROM movimenti"
        " WHERE (categoria IS NULL OR categoria != ?) AND categoria_manuale = 0 ORDER BY data, impronta",
        (TRASFERIMENTO,),
    ).fetchall()
    # entrate per importo, nell'ordine di prima (revisione 1/11): si confronta un'uscita solo con le entrate di pari
    # importo, non con tutti i movimenti; il risultato è lo stesso, la prima entrata valida vince ancora
    entrate: dict[int, list[tuple[str, str, date, str]]] = {}
    for impronta_, conto, giorno, descrizione, importo in righe:
        if importo > 0:
            entrate.setdefault(importo, []).append((impronta_, conto, date.fromisoformat(giorno), descrizione))
    usate: set[str] = set()
    coppie = 0
    with conn:
        for impronta_, conto, giorno, descrizione, importo in righe:
            if importo >= 0 or impronta_ in usate:
                continue
            quando = date.fromisoformat(giorno)
            for e_impronta, e_conto, e_quando, e_descrizione in entrate.get(-importo, ()):
                if (
                    e_impronta in usate
                    or e_conto == conto
                    or abs((e_quando - quando).days) > giorni
                    or not (
                        conto in risparmi or e_conto in risparmi
                        or any(i in (descrizione + " " + e_descrizione).casefold() for i in _INDIZI_TRASFERIMENTO)
                    )
                ):
                    continue
                usate.update((impronta_, e_impronta))
                conn.executemany(
                    "UPDATE movimenti SET categoria = ? WHERE impronta = ?",
                    [(TRASFERIMENTO, impronta_), (TRASFERIMENTO, e_impronta)],
                )
                coppie += 1
                break
    return coppie
