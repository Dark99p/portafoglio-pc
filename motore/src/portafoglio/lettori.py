"""Lettura dei file scaricati dalla banca: il formato si riconosce dal contenuto, non dal nome."""

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import NamedTuple

import openpyxl

from portafoglio.soldi import ImportoNonValido, leggi_importo

_INTESTAZIONE_REVOLUT = ["Type", "Product", "Started Date", "Completed Date", "Description", "Amount"]
_INTESTAZIONE_UNICREDIT = ["Data Registrazione", "Data Valuta", "Descrizione", "Importo (EUR)"]


@dataclass(frozen=True)
class MovimentoGrezzo:
    data: str  # AAAA-MM-GG
    descrizione: str
    importo_cent: int
    nota: str = ""


class FileLetto(NamedTuple):
    banca: str
    movimenti: list[MovimentoGrezzo]
    scartate: int


class FormatoNonRiconosciuto(ValueError):
    """Il file non è un estratto conto di una banca conosciuta."""


def leggi_file(percorso: Path) -> tuple[str, list[MovimentoGrezzo]]:
    letto = leggi_file_dettagli(percorso)
    return letto.banca, letto.movimenti


def leggi_file_dettagli(percorso: Path) -> FileLetto:
    righe = _righe(percorso)
    for i, riga in enumerate(righe[:10]):
        if riga[: len(_INTESTAZIONE_REVOLUT)] == _INTESTAZIONE_REVOLUT:
            return _revolut(riga, righe[i + 1 :])
        if riga[: len(_INTESTAZIONE_UNICREDIT)] == _INTESTAZIONE_UNICREDIT:
            return _unicredit(righe[i + 1 :])
    raise FormatoNonRiconosciuto(f"{percorso.name}: non sembra un estratto conto di Revolut o UniCredit.")


def _righe(percorso: Path) -> list[list[str]]:
    dati = percorso.read_bytes()
    if dati.startswith(b"PK"):
        try:
            libro = openpyxl.load_workbook(io.BytesIO(dati), read_only=True, data_only=True)
            foglio = libro.worksheets[0]
            return [["" if v is None else str(v).strip() for v in riga] for riga in foglio.iter_rows(values_only=True)]
        except Exception as errore:  # zip rotto o zip che non è un foglio Excel
            raise FormatoNonRiconosciuto(f"{percorso.name}: non è un file Excel (.xlsx) leggibile.") from errore
    if dati.startswith(b"\xd0\xcf\x11\xe0"):
        raise FormatoNonRiconosciuto(
            f"{percorso.name}: è un file Excel vecchio (.xls). Aprilo e salvalo come .xlsx o .csv."
        )
    try:
        testo = dati.decode("utf-8-sig")
    except UnicodeDecodeError:
        testo = dati.decode("cp1252")
    if not testo.strip():
        raise FormatoNonRiconosciuto(f"{percorso.name}: il file è vuoto.")
    prima = testo.splitlines()[0]
    separatore = ";" if prima.count(";") > prima.count(",") else ","
    return [[cella.strip() for cella in riga] for riga in csv.reader(io.StringIO(testo), delimiter=separatore)]


def _centesimi_col_punto(testo: str) -> int:
    """Importi Revolut: "-27.99" (punto decimale) in centesimi, senza passare dai float."""
    try:
        valore = Decimal(testo) * 100
    except InvalidOperation as errore:
        raise ImportoNonValido(testo) from errore
    # niente Infinity/NaN né cifre assurde (revisione 1/11): int() darebbe OverflowError, che non è un ValueError
    if not valore.is_finite() or valore.adjusted() > 15 or valore != valore.to_integral_value():
        raise ImportoNonValido(testo)
    return int(valore)


def _revolut(intestazione: list[str], righe: list[list[str]]) -> FileLetto:
    col = {nome: i for i, nome in enumerate(intestazione)}
    movimenti: list[MovimentoGrezzo] = []
    scartate = 0
    for riga in righe:
        if not any(riga):
            continue
        try:
            if riga[col["State"]] != "COMPLETED":
                continue
            importo = _centesimi_col_punto(riga[col["Amount"]])
            commissione = _centesimi_col_punto(riga[col["Fee"]] or "0") if "Fee" in col else 0
            data = date.fromisoformat(riga[col["Completed Date"]][:10]).isoformat()
            movimenti.append(MovimentoGrezzo(data, riga[col["Description"]], importo - commissione))
        except (IndexError, KeyError, ValueError):
            scartate += 1
    return FileLetto("revolut", movimenti, scartate)


def _unicredit(righe: list[list[str]]) -> FileLetto:
    movimenti: list[MovimentoGrezzo] = []
    scartate = 0
    for riga in righe:
        if not any(riga):
            continue
        try:
            giorno, mese, anno = riga[0].split("/")
            if len(anno) != 4:
                raise ValueError(riga[0])
            data = date(int(anno), int(mese), int(giorno)).isoformat()  # rifiuta date impossibili (31/02)
            movimenti.append(MovimentoGrezzo(data, riga[2], leggi_importo(riga[3])))
        except (IndexError, ValueError):
            scartate += 1
    return FileLetto("unicredit", movimenti, scartate)
