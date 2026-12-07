"""Esportazioni: i dati dei mesi scelti, una sola volta, per tutti i formati (CSV, LibreOffice, Excel, PDF)."""

import json
import re
from datetime import date
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio import servizi
from portafoglio.acquisti import articoli_dei_movimenti

# Le parti che si possono includere, come nella tavola (chiave: nome mostrato).
PARTI = {
    "riepilogo": "Riepilogo del mese",
    "movimenti": "Tutti i movimenti",
    "grafici": "Grafici",
    "acquisti": "Acquisti online",
    "categorie": "Categorie e regole",
}
_MESE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_NOMI_MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre", "Ottobre",
              "Novembre", "Dicembre"]


def nome_mese(mese: str) -> str:
    return f"{_NOMI_MESI[int(mese[5:7]) - 1]} {mese[:4]}"


def mesi_disponibili(conn: sqlcipher.Connection) -> list[str]:
    """I mesi che hanno movimenti, dal più recente."""
    return [r[0] for r in conn.execute("SELECT DISTINCT substr(data, 1, 7) FROM movimenti ORDER BY 1 DESC")]


def raccogli(conn: sqlcipher.Connection, mesi: list[str], parti: set[str]) -> dict[str, Any]:
    if not mesi:
        raise ValueError("Scegli almeno un mese.")
    if not parti:
        raise ValueError("Scegli almeno una cosa da includere.")
    if any(not _MESE.match(m) for m in mesi) or not parti <= set(PARTI):
        raise ValueError("Richiesta di esportazione non valida.")
    nomi_conti = {c["id"]: c["nome"] for c in servizi.conti(conn, date.today())}
    articoli = articoli_dei_movimenti(conn)
    risultato: dict[str, Any] = {"parti": sorted(parti), "mesi": [], "acquisti": [], "categorie": []}
    for mese in sorted(set(mesi)):
        anno, numero = int(mese[:4]), int(mese[5:7])
        r = servizi.riepilogo_mese(conn, anno, numero)
        movimenti = []
        if "movimenti" in parti:
            movimenti = [
                {"data": m["data"], "conto": nomi_conti.get(m["conto"], m["conto"]), "descrizione": m["descrizione"],
                 "articoli": articoli.get(m["impronta"], []), "categoria": m["categoria"] or servizi.DA_CONTROLLARE,
                 "importo": m["importo"]}
                for m in sorted(servizi.movimenti(conn, anno, numero), key=lambda m: (m["data"], m["impronta"]))
            ]
        risultato["mesi"].append({
            "mese": mese,
            "nome": nome_mese(mese),
            "entrate": r["entrate"],
            "uscite": r["uscite"],
            "differenza": r["entrate"] - r["uscite"],
            "per_categoria": [{"nome": c["categoria"], "colore": c["colore"], "uscite": c["uscite"]} for c in r["per_categoria"]],
            "per_settimana": [{"inizio": s["inizio"], "fine": s["fine"], "uscite": sum(s["per_conto"].values())}
                              for s in r["per_settimana"]],
            "movimenti": movimenti,
        })
    if "acquisti" in parti:
        conto_del_movimento = dict(conn.execute("SELECT impronta, conto FROM movimenti").fetchall())
        for data, negozio, totale, valuta, elenco, movimento in conn.execute(
            "SELECT data, negozio, totale_cent, valuta, articoli, movimento FROM ordini ORDER BY data, id"
        ):
            if data[:7] in mesi:
                risultato["acquisti"].append({
                    "data": data, "negozio": negozio, "totale": totale, "valuta": valuta, "articoli": json.loads(elenco),
                    "conto": nomi_conti.get(conto_del_movimento.get(movimento, ""), "") if movimento else "",
                })
    if "categorie" in parti:
        regole: dict[str, list[str]] = {}
        for testo, categoria in conn.execute("SELECT testo, categoria FROM regole ORDER BY id"):
            regole.setdefault(categoria, []).append(testo)
        risultato["categorie"] = [
            {"nome": nome, "colore": colore, "regole": regole.get(nome, [])}
            for nome, colore in conn.execute("SELECT nome, colore FROM categorie ORDER BY nome")
        ]
    return risultato
