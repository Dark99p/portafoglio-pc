"""Report del lunedì: la settimana appena finita (lunedì-domenica), solo dai dati locali. Importi in centesimi."""

import calendar
import re
from datetime import date, datetime, timedelta
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.acquisti import articoli_dei_movimenti
from portafoglio.servizi import COLORE_DA_CONTROLLARE, DA_CONTROLLARE, TRASFERIMENTO

# Le spese: uscite che non sono trasferimenti tra conti e non stanno su un conto di risparmio.
_SPESE = (
    "SELECT m.conto, m.data, m.descrizione, -m.importo_cent, m.categoria, m.impronta FROM movimenti m JOIN conti c ON c.id = m.conto"
    " WHERE m.data BETWEEN ? AND ? AND m.importo_cent < 0 AND c.risparmio = 0"
    " AND (m.categoria IS NULL OR m.categoria != ?)"
)


_PREFISSI = re.compile(r"^(PAGAMENTO POS|ADDEBITO DIRETTO|BONIFICO A FAVORE DI|BONIFICO|PAYPAL \*|POS \d+)\s*", re.IGNORECASE)
_RUMORE = re.compile(r"\b\d{1,2}/\d{4}\b|\b\d+\b|\bMILANO\b", re.IGNORECASE)


def nome_negozio(descrizione: str) -> str:
    """"PAGAMENTO POS ESSELUNGA; MILANO" -> "Esselunga" (come nomeNegozio in formato.ts dell'interfaccia)."""
    testo = _PREFISSI.sub("", descrizione.split(";")[0])
    testo = " ".join(_RUMORE.sub("", testo).replace("*", "").split())
    if not testo:
        return descrizione
    return testo.title() if testo == testo.upper() else testo


def lunedi_di(giorno: date) -> date:
    """Il lunedì della settimana di quel giorno."""
    return giorno - timedelta(days=giorno.weekday())


def _spese(conn: sqlcipher.Connection, dal: date, al: date) -> list[tuple[str, str, str, int, str | None, str]]:
    return conn.execute(_SPESE, (dal.isoformat(), al.isoformat(), TRASFERIMENTO)).fetchall()


def report_settimana(conn: sqlcipher.Connection, lunedi: date) -> dict[str, Any]:
    """Il report che si crea quel lunedì: copre i 7 giorni prima (da lunedì a domenica)."""
    if lunedi.weekday() != 0:
        raise ValueError("Il report si crea di lunedì: scegli un lunedì.")
    inizio, fine = lunedi - timedelta(days=7), lunedi - timedelta(days=1)
    spese = _spese(conn, inizio, fine)
    speso = sum(r[3] for r in spese)
    speso_prima = sum(r[3] for r in _spese(conn, inizio - timedelta(days=7), inizio - timedelta(days=1)))

    conti = conn.execute("SELECT id, nome, banca, colore FROM conti WHERE risparmio = 0 ORDER BY rowid").fetchall()
    nomi = {i: nome or banca for i, nome, banca, _ in conn.execute("SELECT id, nome, banca, colore FROM conti")}
    per_conto = [
        {"id": i, "nome": nome or banca, "colore": colore, "speso": sum(r[3] for r in spese if r[0] == i)}
        for i, nome, banca, colore in conti
    ]
    per_conto.sort(key=lambda c: -c["speso"])  # sort stabile: a parità resta l'ordine dei conti

    colori = dict(conn.execute("SELECT nome, colore FROM categorie").fetchall())
    per_categoria: dict[str, int] = {}
    for r in spese:
        per_categoria[r[4] or DA_CONTROLLARE] = per_categoria.get(r[4] or DA_CONTROLLARE, 0) + r[3]
    categorie = [
        {"categoria": nome, "speso": valore, "colore": colori.get(nome, COLORE_DA_CONTROLLARE)}
        for nome, valore in sorted(per_categoria.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    articoli = articoli_dei_movimenti(conn)
    piu_alte = [
        {"data": r[1], "descrizione": nome_negozio(r[2]), "importo": r[3], "categoria": r[4] or DA_CONTROLLARE,
         "conto": nomi.get(r[0], r[0]), "articoli": articoli.get(r[5], [])}
        for r in sorted(spese, key=lambda r: (-r[3], r[1]))[:3]
    ]

    # "Il mese finora": dal 1° del mese della domenica fino a lei, contro lo stesso numero di giorni del mese prima.
    primo = fine.replace(day=1)
    mese_prima = (primo - timedelta(days=1)).replace(day=1)
    giorno_prima = min(fine.day, calendar.monthrange(mese_prima.year, mese_prima.month)[1])
    mese = {
        "nome": f"{fine.year:04d}-{fine.month:02d}",
        "giorni": fine.day,
        "speso": sum(r[3] for r in _spese(conn, primo, fine)),
        "prima": sum(r[3] for r in _spese(conn, mese_prima, mese_prima.replace(day=giorno_prima))),
    }
    return {
        "lunedi": lunedi.isoformat(),
        "inizio": inizio.isoformat(),
        "fine": fine.isoformat(),
        "generato_il": datetime.now().isoformat(timespec="minutes"),
        "speso": speso,
        "speso_prima": speso_prima,
        "differenza": speso - speso_prima,
        "per_conto": per_conto,
        "per_categoria": categorie,
        "piu_alte": piu_alte,
        "mese": mese,
    }


def elenco_report(conn: sqlcipher.Connection, oggi: date, quanti: int = 12) -> list[dict[str, Any]]:
    """Gli ultimi lunedì (dal più recente) a partire dalla prima settimana con movimenti, e se il PDF c'è già."""
    primo = conn.execute("SELECT min(data) FROM movimenti").fetchone()[0]
    ultimo = lunedi_di(oggi)
    if not primo:
        return [{"lunedi": ultimo.isoformat(), "pdf": False}]
    fatti = {r[0] for r in conn.execute("SELECT lunedi FROM report WHERE percorso_pdf != ''")}
    lunedi, risultato = ultimo, []
    limite = lunedi_di(date.fromisoformat(primo)) + timedelta(days=7)  # il primo report utile copre la prima settimana
    while lunedi >= limite and len(risultato) < quanti:
        risultato.append({"lunedi": lunedi.isoformat(), "pdf": lunedi.isoformat() in fatti})
        lunedi -= timedelta(days=7)
    return risultato or [{"lunedi": ultimo.isoformat(), "pdf": False}]
