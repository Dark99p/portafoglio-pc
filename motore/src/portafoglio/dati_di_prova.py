"""Generatore di file bancari FINTI (agosto - 23 ottobre 2026), nel formato di UniCredit e Revolut.

Tutto è inventato: IBAN con prefisso IT00, negozi comuni, importi casuali ma sempre uguali a parità di seme.
Uso: python -m portafoglio.dati_di_prova <cartella>
"""

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import openpyxl

INIZIO = date(2026, 8, 1)
FINE = date(2026, 10, 23)
IBAN_FINTO = "IT00X0200800000000000004821"


def _giorni():
    giorno = INIZIO
    while giorno <= FINE:
        yield giorno
        giorno += timedelta(days=1)


def _unicredit(r: random.Random) -> list[tuple[date, str, int]]:
    righe: list[tuple[date, str, int]] = []
    for g in _giorni():
        if g.day == 1:
            righe.append((g, "BONIFICO AFFITTO " + g.strftime("%m/%Y"), -42000))
        if g.day == 3:
            righe.append((g, "ADDEBITO DIRETTO ILIAD", -999))
        if g.day == 10:
            righe.append((g, "STIPENDIO " + g.strftime("%m/%Y"), 95000))
        if g.day == 16:
            righe.append((g, "BONIFICO A FAVORE DI REVOLUT", -20000))
        if g.day == 20:
            righe.append((g, "ADDEBITO DIRETTO ENEL ENERGIA", -r.randint(4000, 7000)))
        if g.weekday() == 0:
            righe.append((g, "PAGAMENTO POS TRENORD MILANO", -1900))
        if g.weekday() == 5:
            negozio = r.choice(["ESSELUNGA", "ESSELUNGA", "COOP LOMBARDIA", "LIDL"])
            righe.append((g, f"PAGAMENTO POS {negozio}; MILANO", -r.randint(2500, 5200)))
        if r.random() < 0.06:
            righe.append((g, "POS 4821 TABACCHI 23", -500))
    return righe


def _revolut(r: random.Random) -> list[tuple[date, str, str, int]]:
    righe: list[tuple[date, str, str, int]] = []
    for g in _giorni():
        if g.day == 16:
            righe.append((g, "TOPUP", "Top-up by *4821", 20000))
        if g.day == 18:
            righe.append((g, "CARD_PAYMENT", "Spotify", -1099))
        if g.day == 21:
            righe.append((g, "CARD_PAYMENT", "Netflix", -699))
        if g.day in (7, 21):
            righe.append((g, "CARD_PAYMENT", "Amazon", -r.randint(900, 4500)))
        if r.random() < 0.18:
            righe.append((g, "CARD_PAYMENT", "Bar Centrale", -r.choice([120, 150, 420, 650])))
        if r.random() < 0.05:
            righe.append((g, "CARD_PAYMENT", "PIADINERIA DA GINO", -r.randint(700, 1200)))
    righe.append((date(2026, 9, 12), "CARD_PAYMENT", "Zalando", -5990))
    righe.append((date(2026, 10, 9), "CARD_PAYMENT", "PAYPAL *VINTED", -1800))
    return sorted(righe)


def _euro_punto(centesimi: int) -> str:
    segno = "-" if centesimi < 0 else ""
    return f"{segno}{abs(centesimi) // 100}.{abs(centesimi) % 100:02d}"


def _euro_virgola(centesimi: int) -> str:
    return _euro_punto(centesimi).replace(".", ",")


def genera(cartella: Path, seme: int = 42) -> list[Path]:
    r = random.Random(seme)
    cartella.mkdir(parents=True, exist_ok=True)

    uc = cartella / "unicredit-ago-ott-2026.csv"
    with uc.open("w", encoding="utf-8", newline="") as f:
        scrittore = csv.writer(f, delimiter=";", lineterminator="\n")
        scrittore.writerow(["Conto", IBAN_FINTO])
        scrittore.writerow(["Data Registrazione", "Data Valuta", "Descrizione", "Importo (EUR)"])
        for g, descrizione, cent in sorted(_unicredit(r), reverse=True):
            scrittore.writerow([g.strftime("%d/%m/%Y")] * 2 + [descrizione, _euro_virgola(cent)])

    intestazione = ["Type", "Product", "Started Date", "Completed Date", "Description", "Amount", "Fee", "Currency", "State", "Balance"]
    saldo = 30000
    righe_rv: list[list[str]] = []
    for g, tipo, descrizione, cent in _revolut(r):
        saldo += cent
        ora = f"{r.randint(8, 21):02d}:{r.randint(0, 59):02d}:00"
        istante = f"{g.isoformat()} {ora}"
        righe_rv.append([tipo, "Current", istante, istante, descrizione, _euro_punto(cent), "0.00", "EUR", "COMPLETED", _euro_punto(saldo)])

    rv_csv = cartella / "revolut-ago-ott-2026.csv"
    with rv_csv.open("w", encoding="utf-8", newline="") as f:
        scrittore = csv.writer(f, lineterminator="\n")
        scrittore.writerow(intestazione)
        scrittore.writerows(righe_rv)

    rv_xlsx = cartella / "revolut-ago-ott-2026.xlsx"
    libro = openpyxl.Workbook()
    foglio = libro.active
    assert foglio is not None
    foglio.append(intestazione)
    for riga in righe_rv:
        foglio.append(riga)
    libro.save(rv_xlsx)
    return [uc, rv_csv, rv_xlsx]


if __name__ == "__main__":
    for percorso in genera(Path(sys.argv[1] if len(sys.argv) > 1 else "dati-di-prova")):
        print(percorso)
