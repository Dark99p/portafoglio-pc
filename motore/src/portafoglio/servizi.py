"""Calcoli per le schermate: totali, categorie, settimane, saldi. Tutti gli importi sono in centesimi."""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

TRASFERIMENTO = "Trasferimento tra conti"
DA_CONTROLLARE = "Da controllare"
COLORE_DA_CONTROLLARE = "#64748b"  # riservato: nessuna categoria può usarlo


@dataclass(frozen=True)
class Settimana:
    inizio: date
    fine: date


def settimane_del_mese(anno: int, mese: int) -> list[Settimana]:
    """Settimane da lunedì a domenica, tagliate ai confini del mese."""
    ultimo = date(anno, mese, calendar.monthrange(anno, mese)[1])
    giorno = date(anno, mese, 1)
    settimane: list[Settimana] = []
    while giorno <= ultimo:
        fine = min(giorno + timedelta(days=6 - giorno.weekday()), ultimo)
        settimane.append(Settimana(giorno, fine))
        giorno = fine + timedelta(days=1)
    return settimane


def _limiti(anno: int, mese: int) -> tuple[str, str]:
    return date(anno, mese, 1).isoformat(), date(anno, mese, calendar.monthrange(anno, mese)[1]).isoformat()


def _id_conti(conn: sqlcipher.Connection, conto: str | None, senza_risparmi: bool = False) -> list[str]:
    """I conti scelti: uno solo, oppure tutti (senza i risparmi, se richiesto, per i grafici delle spese)."""
    tutti = conn.execute("SELECT id, risparmio FROM conti ORDER BY rowid").fetchall()
    if conto is not None:
        return [c for c, _ in tutti if c == conto]
    return [c for c, risparmio in tutti if not (senza_risparmi and risparmio)]


def riepilogo_mese(conn: sqlcipher.Connection, anno: int, mese: int, conto: str | None = None) -> dict[str, Any]:
    inizio, fine = _limiti(anno, mese)
    righe = conn.execute(
        "SELECT conto, data, importo_cent, categoria FROM movimenti"
        " WHERE data BETWEEN ? AND ? AND (? IS NULL OR conto = ?) AND (categoria IS NULL OR categoria != ?)"
        # senza un conto scelto, i risparmi restano fuori dalle spese (contano solo nei saldi)
        " AND (? IS NOT NULL OR conto NOT IN (SELECT id FROM conti WHERE risparmio = 1))",
        (inizio, fine, conto, conto, TRASFERIMENTO, conto),
    ).fetchall()
    colori = dict(conn.execute("SELECT nome, colore FROM categorie").fetchall())
    entrate = sum(r[2] for r in righe if r[2] > 0)
    uscite = -sum(r[2] for r in righe if r[2] < 0)

    per_categoria: dict[str, int] = {}
    for _, _, importo, categoria in righe:
        if importo < 0:
            nome = categoria or DA_CONTROLLARE
            per_categoria[nome] = per_categoria.get(nome, 0) - importo
    categorie = [
        {"categoria": nome, "uscite": valore, "colore": colori.get(nome, COLORE_DA_CONTROLLARE)}
        for nome, valore in sorted(per_categoria.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    ids = _id_conti(conn, conto, senza_risparmi=True)
    per_settimana = []
    for s in settimane_del_mese(anno, mese):
        per_conto = {i: 0 for i in ids}
        for c, giorno, importo, _ in righe:
            if importo < 0 and s.inizio.isoformat() <= giorno <= s.fine.isoformat() and c in per_conto:
                per_conto[c] -= importo
        per_settimana.append({"inizio": s.inizio.isoformat(), "fine": s.fine.isoformat(), "per_conto": per_conto})

    giorni = calendar.monthrange(anno, mese)[1]
    spese_del_giorno = [0] * (giorni + 1)
    for _, giorno, importo, _ in righe:
        if importo < 0:
            spese_del_giorno[int(giorno[8:10])] -= importo
    cumulato, totale = [], 0
    for g in range(1, giorni + 1):
        totale += spese_del_giorno[g]
        cumulato.append({"giorno": g, "uscite": totale})

    return {
        "mese": f"{anno:04d}-{mese:02d}",
        "entrate": entrate,
        "uscite": uscite,
        "differenza": entrate - uscite,
        "movimenti": len(righe),
        "per_categoria": categorie,
        "per_settimana": per_settimana,
        "cumulato": cumulato,
    }


def _saldo(conn: sqlcipher.Connection, conto: str, fino_a: date) -> int:
    return conn.execute(
        "SELECT c.saldo_iniziale_cent + coalesce((SELECT sum(importo_cent) FROM movimenti m"
        " WHERE m.conto = c.id AND m.data <= ?), 0) FROM conti c WHERE c.id = ?",
        (fino_a.isoformat(), conto),
    ).fetchone()[0]


def saldi_mensili(conn: sqlcipher.Connection, fino_a: date, mesi: int = 6) -> list[dict[str, Any]]:
    """Saldo di fine mese per conto, per gli ultimi `mesi` mesi (l'ultimo si ferma a `fino_a`)."""
    risultato = []
    for indietro in range(mesi - 1, -1, -1):
        anno, mese = fino_a.year, fino_a.month - indietro
        while mese < 1:
            anno, mese = anno - 1, mese + 12
        fine = fino_a if indietro == 0 else date(anno, mese, calendar.monthrange(anno, mese)[1])
        per_conto = {c: _saldo(conn, c, fine) for c in _id_conti(conn, None)}
        risultato.append({"mese": f"{anno:04d}-{mese:02d}", "per_conto": per_conto, "totale": sum(per_conto.values())})
    return risultato


def conti(conn: sqlcipher.Connection, fino_a: date) -> list[dict[str, Any]]:
    righe = conn.execute(
        "SELECT id, banca, nome, tipo, colore, risparmio,"
        " EXISTS (SELECT 1 FROM conti_banca b WHERE b.conto = conti.id AND b.sessione IS NOT NULL)"
        " FROM conti ORDER BY rowid"
    ).fetchall()
    return [
        {"id": i, "banca": banca, "nome": nome or banca, "tipo": tipo, "colore": colore, "saldo": _saldo(conn, i, fino_a),
         "risparmio": bool(risparmio), "collegato": bool(collegato)}
        for i, banca, nome, tipo, colore, risparmio, collegato in righe
    ]


def anni_con_movimenti(conn: sqlcipher.Connection) -> list[int]:
    """Gli anni in cui c'è almeno un movimento, dal più recente."""
    righe = conn.execute("SELECT DISTINCT substr(data, 1, 4) FROM movimenti ORDER BY 1 DESC").fetchall()
    return [int(r[0]) for r in righe if r[0].isdigit()]


def movimenti(
    conn: sqlcipher.Connection,
    anno: int | None = None,
    mese: int | None = None,
    conto: str | None = None,
    categoria: str | None = None,
    testo: str | None = None,
    settimana_inizio: date | None = None,
) -> list[dict[str, Any]]:
    condizioni, parametri = [], []
    if anno and not mese:  # tutto l'anno
        condizioni.append("data BETWEEN ? AND ?")
        parametri += [f"{anno:04d}-01-01", f"{anno:04d}-12-31"]
    if anno and mese:
        inizio, fine = _limiti(anno, mese)
        if settimana_inizio:
            s = next((s for s in settimane_del_mese(anno, mese) if s.inizio == settimana_inizio), None)
            if s:
                inizio, fine = s.inizio.isoformat(), s.fine.isoformat()
        condizioni.append("data BETWEEN ? AND ?")
        parametri += [inizio, fine]
    if conto:
        condizioni.append("conto = ?")
        parametri.append(conto)
    if categoria == DA_CONTROLLARE:
        condizioni.append("categoria IS NULL")
    elif categoria:
        condizioni.append("categoria = ?")
        parametri.append(categoria)
    if testo:
        # % e _ del testo cercato valgono come lettere, non come jolly di LIKE (revisione 1/11)
        letterale = testo.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        condizioni.append("(lower(descrizione) LIKE ? ESCAPE '!' OR lower(nota) LIKE ? ESCAPE '!')")
        parametri += [f"%{letterale}%"] * 2
    dove = " WHERE " + " AND ".join(condizioni) if condizioni else ""
    righe = conn.execute(
        "SELECT impronta, conto, data, descrizione, nota, importo_cent, categoria, categoria_manuale FROM movimenti"
        + dove + " ORDER BY data DESC, impronta",
        parametri,
    ).fetchall()
    chiavi = ("impronta", "conto", "data", "descrizione", "nota", "importo", "categoria", "categoria_manuale")
    return [dict(zip(chiavi, r)) for r in righe]
