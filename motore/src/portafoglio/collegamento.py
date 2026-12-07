"""Conti collegati con Enable Banking: sessioni, conti e movimenti nel database cifrato."""

import hashlib
import re
from collections import Counter
from datetime import date, timedelta
from typing import Any, Protocol

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.enable_banking import ErroreBanca, converti, descrizione_leggibile
from portafoglio.importazione import abbina_trasferimenti, impronta, regole_salvate
from portafoglio.regole import categoria_per

# Gli stessi 12 colori dei conti dell'interfaccia (PALETTE.slice(9) in palette.ts).
COLORI_CONTI: tuple[str, ...] = (
    "#0d9488", "#7c3aed", "#2563eb", "#db2777", "#ea580c", "#ca8a04",
    "#16a34a", "#0891b2", "#be185d", "#65a30d", "#b45309", "#475569",
)
GIORNI_SENZA_CLIENTE = 89  # le banche danno di sicuro 90 giorni di storico; di più solo subito dopo il consenso
MARGINE_GIORNI = 5  # rilegge qualche giorno già visto: la banca può contabilizzare in ritardo


class Banca(Protocol):
    def saldo(self, uid: str) -> int | None: ...
    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]: ...


def _id_conto(conn: sqlcipher.Connection, banca: str, conto: dict[str, Any]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", banca.casefold()).strip("-") or "banca"
    iban = str((conto.get("account_id") or {}).get("iban") or "")
    finale = re.sub(r"\D", "", iban)[-4:] or str(conto["uid"])[:4]
    candidato, n = f"{base}-{finale}", 2
    while conn.execute("SELECT 1 FROM conti WHERE id = ?", (candidato,)).fetchone():
        candidato, n = f"{base}-{finale}-{n}", n + 1
    return candidato


def _colore_libero(conn: sqlcipher.Connection) -> str:
    usati = {r[0].lower() for r in conn.execute("SELECT colore FROM conti")}
    for colore in COLORI_CONTI:
        if colore not in usati:
            return colore
    raise ValueError("Hai già 12 conti: non ci sono più colori liberi.")


def impronta_conto(banca: str, conto: dict[str, Any]) -> str:
    """Identità del conto che non cambia tra un consenso e l'altro (gli uid invece cambiano)."""
    valore = conto.get("identification_hash") or str((conto.get("account_id") or {}).get("iban") or "")
    if not valore:
        return "uid:" + str(conto["uid"])
    return hashlib.sha256(f"{banca.casefold()}|{valore}".encode()).hexdigest()


def _e_risparmio(conto: dict[str, Any]) -> bool:
    """Salvadanai e sottoconti (es. i pocket di Revolut): conto di risparmio o senza IBAN e non di pagamento."""
    tipo = str(conto.get("cash_account_type") or "")
    senza_iban = not (conto.get("account_id") or {}).get("iban")
    return tipo == "SVGS" or (senza_iban and tipo not in ("", "CACC"))


def salva_sessione(conn: sqlcipher.Connection, sessione: dict[str, Any], banca: str, paese: str, adesso: str) -> list[str]:
    """Registra il consenso e collega i conti: quelli già noti si ritrovano dall'impronta, i nuovi si creano.

    Rende gli id dei conti, nell'ordine della banca. I consensi rimasti senza conti (sostituiti da questo) si tolgono.
    """
    valido_fino = str((sessione.get("access") or {}).get("valid_until") or "")[:10]
    id_sessione = sessione["session_id"]
    ids: list[str] = []
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessioni_banca (id, banca, paese, valido_fino, creata_il) VALUES (?, ?, ?, ?, ?)",
            (id_sessione, banca, paese, valido_fino, adesso),
        )
        for conto in sessione.get("accounts", []):
            impronta = impronta_conto(banca, conto)
            gia = conn.execute(
                "SELECT conto FROM conti_banca WHERE impronta = ? OR impronta = ?", (impronta, "uid:" + str(conto["uid"]))
            ).fetchone()
            if gia:
                conn.execute("UPDATE conti_banca SET uid = ?, sessione = ?, impronta = ? WHERE conto = ?",
                             (conto["uid"], id_sessione, impronta, gia[0]))
                ids.append(gia[0])
                continue
            nuovo = _id_conto(conn, banca, conto)
            conn.execute(
                # nome vuoto = si vede il nome della banca; "name" di Enable Banking è l'intestatario, non il conto
                "INSERT INTO conti (id, banca, nome, tipo, colore, data_saldo_iniziale, risparmio)"
                " VALUES (?, ?, '', ?, ?, ?, ?)",
                (nuovo, banca, "risparmio" if _e_risparmio(conto) else "corrente", _colore_libero(conn), adesso[:10],
                 int(_e_risparmio(conto))),
            )
            conn.execute("INSERT INTO conti_banca (conto, impronta, uid, sessione) VALUES (?, ?, ?, ?)",
                         (nuovo, impronta, conto["uid"], id_sessione))
            ids.append(nuovo)
        conn.execute("DELETE FROM sessioni_banca WHERE id NOT IN (SELECT sessione FROM conti_banca WHERE sessione IS NOT NULL)")
    return ids


def collegamenti(conn: sqlcipher.Connection) -> list[dict[str, Any]]:
    risultato = []
    for id_, banca, paese, valido_fino in conn.execute(
        "SELECT id, banca, paese, valido_fino FROM sessioni_banca ORDER BY creata_il"
    ).fetchall():
        conti = [r[0] for r in conn.execute(
            "SELECT b.conto FROM conti_banca b JOIN conti c ON c.id = b.conto WHERE b.sessione = ? ORDER BY c.rowid", (id_,)
        )]
        risultato.append({"id": id_, "banca": banca, "paese": paese, "valido_fino": valido_fino, "conti": conti})
    return risultato


def _impronta_banca(conto: str, riferimento: str) -> str:
    return hashlib.sha256(f"eb|{conto}|{riferimento}".encode()).hexdigest()


def data_inizio(ultimo: str | None, oggi: date) -> date:
    """Da quando chiedere i movimenti: dal 1° gennaio la prima volta, poi dall'ultimo meno 5 giorni (massimo 89 indietro)."""
    if ultimo:
        return max(oggi - timedelta(days=GIORNI_SENZA_CLIENTE), date.fromisoformat(ultimo) - timedelta(days=MARGINE_GIORNI))
    return date(oggi.year, 1, 1)


def scarica(banca: Banca, uid: str, dal: date, oggi: date, primo: bool) -> list[dict[str, Any]]:
    try:
        return banca.movimenti(uid, dal.isoformat(), oggi.isoformat())
    except ErroreBanca:
        # alcune banche non danno tutto lo storico chiesto (dal 1° gennaio): si ripiega sugli ultimi 89 giorni
        ripiego = oggi - timedelta(days=GIORNI_SENZA_CLIENTE)
        if not primo or dal >= ripiego:
            raise
        return banca.movimenti(uid, ripiego.isoformat(), oggi.isoformat())


def aggiorna(conn: sqlcipher.Connection, banca: Banca, adesso: str) -> dict[str, Any]:
    """Scarica i movimenti nuovi di tutti i conti collegati e allinea il saldo a quello della banca.

    Primo scaricamento di un conto: dal 1° gennaio dell'anno in corso. Poi: dall'ultimo movimento meno 5 giorni,
    al massimo 89 giorni indietro. "storico" dice, per i conti scaricati la prima volta, da che data sono arrivati i dati.
    """
    oggi = date.fromisoformat(adesso[:10])
    regole = regole_salvate(conn)
    totale: dict[str, Any] = {"conti": 0, "nuovi": 0, "doppioni": 0, "storico": {}}
    for uid, conto in conn.execute(
        "SELECT b.uid, b.conto FROM conti_banca b JOIN conti c ON c.id = b.conto WHERE b.sessione IS NOT NULL ORDER BY c.rowid"
    ).fetchall():
        ultimo = conn.execute(
            "SELECT max(data) FROM movimenti WHERE conto = ? AND origine = 'banca'", (conto,)
        ).fetchone()[0]
        dal = data_inizio(ultimo, oggi)
        movimenti = [m for m in (converti(t) for t in scarica(banca, uid, dal, oggi, primo=not ultimo)) if m]
        if not ultimo and movimenti:
            totale["storico"][conto] = min(m.data for m in movimenti)
        # il saldo prima di scrivere (revisione 1/11): la rete non tiene il database bloccato in scrittura
        saldo = banca.saldo(uid)
        viste: Counter[tuple[str, int, str]] = Counter()
        with conn:
            for m in movimenti:
                chiave = (m.data, m.importo_cent, " ".join(m.descrizione.casefold().split()))
                viste[chiave] += 1
                # l'impronta usa il testo intero della banca (come prima), la descrizione salvata quello leggibile
                firma = _impronta_banca(conto, m.nota) if m.nota else impronta(conto, m, viste[chiave])
                descrizione = descrizione_leggibile(m.descrizione)
                cursore = conn.execute(
                    "INSERT OR IGNORE INTO movimenti"
                    " (impronta, conto, data, descrizione, importo_cent, categoria, origine, creato_il, nota)"
                    " VALUES (?, ?, ?, ?, ?, ?, 'banca', ?, '')",
                    (firma, conto, m.data, descrizione, m.importo_cent, categoria_per(descrizione, regole), adesso),
                )
                totale["nuovi" if cursore.rowcount == 1 else "doppioni"] += 1
            if saldo is not None:
                somma = conn.execute(
                    "SELECT coalesce(sum(importo_cent), 0) FROM movimenti WHERE conto = ? AND data <= ?", (conto, oggi.isoformat())
                ).fetchone()[0]
                conn.execute("UPDATE conti SET saldo_iniziale_cent = ? WHERE id = ?", (saldo - somma, conto))
        totale["conti"] += 1
    abbina_trasferimenti(conn)
    return totale


def scollega(conn: sqlcipher.Connection, sessione: str) -> None:
    """Toglie il collegamento; conti, movimenti e impronte restano (ricollegando si ritrovano gli stessi conti)."""
    with conn:
        conn.execute("UPDATE conti_banca SET sessione = NULL WHERE sessione = ?", (sessione,))
        conn.execute("DELETE FROM sessioni_banca WHERE id = ?", (sessione,))
