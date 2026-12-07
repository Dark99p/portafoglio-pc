"""PDF del report del lunedì (tema chiaro, adatto alla stampa) e recupero dei report delle settimane perse."""

import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fpdf import FPDF
from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio.report import lunedi_di, report_settimana
from portafoglio.soldi import scrivi_importo

logging.getLogger("fontTools.subset").setLevel(logging.ERROR)  # avvisi innocui sui caratteri di Windows

MASSIMO_SETTIMANE = 8  # dopo mesi di PC spento non si riempie la cartella di report vecchi
_MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
         "novembre", "dicembre"]
# Caratteri di Windows con € e − (letti dal sistema, non copiati nel progetto); in ordine di preferenza.
_FONT = [Path(r"C:\Windows\Fonts\segoeui.ttf"), Path(r"C:\Windows\Fonts\arial.ttf")]
_FONT_GRASSETTO = [Path(r"C:\Windows\Fonts\segoeuib.ttf"), Path(r"C:\Windows\Fonts\arialbd.ttf")]
_INCHIOSTRO, _GRIGIO, _ROSSO, _LINEA = (15, 23, 42), (71, 85, 105), (194, 65, 12), (229, 231, 235)


def _rgb(colore: str) -> tuple[int, int, int]:
    return int(colore[1:3], 16), int(colore[3:5], 16), int(colore[5:7], 16)


def _giorno(iso: str) -> str:
    return f"{int(iso[8:10])} {_MESI[int(iso[5:7]) - 1]}"


def _periodo(inizio: str, fine: str) -> str:
    if inizio[5:7] == fine[5:7]:
        return f"{int(inizio[8:10])}–{_giorno(fine)}"
    return f"{_giorno(inizio)} – {_giorno(fine)}"


def _primo_esistente(percorsi: list[Path]) -> Path:
    for p in percorsi:
        if p.is_file():
            return p
    raise FileNotFoundError("Nessun carattere di Windows trovato per il PDF.")


def scrivi_pdf(report: dict[str, Any], percorso: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_title(f"Report {report['lunedi']}")
    pdf.set_creator("Portafoglio")
    pdf.add_font("Testo", "", str(_primo_esistente(_FONT)))
    pdf.add_font("Testo", "B", str(_primo_esistente(_FONT_GRASSETTO)))
    pdf.set_margins(18, 18, 18)
    pdf.add_page()
    larghezza = pdf.w - 36

    def testo(t: str, dim: float = 11, stile: str = "", colore: tuple[int, int, int] = _INCHIOSTRO, alt: float = 6) -> None:
        pdf.set_font("Testo", stile, dim)
        pdf.set_text_color(*colore)
        pdf.multi_cell(larghezza, alt, t, new_x="LMARGIN", new_y="NEXT")

    def riga(sinistra: str, destra: str, stile: str = "") -> None:
        pdf.set_font("Testo", stile, 11)
        pdf.set_text_color(*_INCHIOSTRO)
        pdf.cell(larghezza * 0.7, 7, sinistra)
        pdf.cell(larghezza * 0.3, 7, destra, align="R", new_x="LMARGIN", new_y="NEXT")

    def titolo_sezione(t: str) -> None:
        pdf.ln(5)
        pdf.set_draw_color(*_LINEA)
        pdf.line(18, pdf.get_y(), 18 + larghezza, pdf.get_y())
        pdf.ln(3)
        testo(t, 13, "B", alt=8)

    lunedi = report["lunedi"]
    testo(f"Lunedì {_giorno(lunedi)} · generato il {datetime.now():%d/%m/%Y alle %H:%M}", 9, colore=_GRIGIO)
    testo(f"Settimana {_periodo(report['inizio'], report['fine'])}", 20, "B", alt=10)
    pdf.ln(2)
    testo("Hai speso", 11, colore=_GRIGIO)
    testo(scrivi_importo(report["speso"]), 28, "B", _ROSSO, alt=13)
    differenza = report["differenza"]
    if differenza == 0:
        confronto = f"Come la settimana prima ({scrivi_importo(report['speso_prima'])})"
    else:
        freccia = "più" if differenza > 0 else "meno"
        confronto = f"{scrivi_importo(abs(differenza))} in {freccia} della settimana prima ({scrivi_importo(report['speso_prima'])})"
    testo(confronto, 10, colore=_GRIGIO)
    pdf.ln(2)
    for c in report["per_conto"]:
        riga(c["nome"], scrivi_importo(c["speso"]))

    titolo_sezione("Per cosa")
    if not report["per_categoria"]:
        testo("Nessuna spesa in questa settimana.", 11, colore=_GRIGIO)
    massimo = max([c["speso"] for c in report["per_categoria"]] or [1])
    for c in report["per_categoria"]:
        riga(c["categoria"], scrivi_importo(c["speso"]))
        pdf.set_fill_color(238, 240, 243)
        pdf.rect(18, pdf.get_y(), larghezza, 2.5, style="F")
        pdf.set_fill_color(*_rgb(c["colore"]))
        pdf.rect(18, pdf.get_y(), max(1.0, larghezza * c["speso"] / massimo), 2.5, style="F")
        pdf.ln(5)

    if report["piu_alte"]:
        titolo_sezione("Le spese più alte" if len(report["piu_alte"]) > 1 else "La spesa più alta")
        for s in report["piu_alte"]:
            riga(s["descrizione"], scrivi_importo(s["importo"]), "B")
            testo(f"{_giorno(s['data'])} · {s['categoria']} · {s['conto']}", 9, colore=_GRIGIO, alt=5)
            pdf.ln(1)

    mese = report["mese"]
    nome_mese = _MESI[int(mese["nome"][5:7]) - 1]
    mese_prima = _MESI[(int(mese["nome"][5:7]) + 10) % 12]
    titolo_sezione(f"{nome_mese.capitalize()} finora")
    testo(f"{scrivi_importo(mese['speso'])} spesi in {mese['giorni']} {'giorno' if mese['giorni'] == 1 else 'giorni'}. "
          f"A {mese_prima}, allo stesso giorno, eri a {scrivi_importo(mese['prima'])}.")
    pdf.ln(6)
    testo("Trasferimenti tra i tuoi conti e conti di risparmio non sono contati come spese. "
          "Creato da Portafoglio su questo PC, solo con i dati locali.", 8, colore=_GRIGIO, alt=4)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(percorso))


def crea_report_mancanti(conn: sqlcipher.Connection, oggi: date, cartella: Path) -> list[date]:
    """Crea il PDF di ogni lunedì mancante fino all'ultimo lunedì (oggi compreso). Rende i lunedì creati."""
    primo = conn.execute("SELECT min(data) FROM movimenti").fetchone()[0]
    if not primo:
        return []
    ultimo = lunedi_di(oggi)
    fatto = conn.execute("SELECT max(lunedi) FROM report WHERE percorso_pdf != ''").fetchone()[0]
    inizio = date.fromisoformat(fatto) + timedelta(days=7) if fatto else lunedi_di(date.fromisoformat(primo)) + timedelta(days=7)
    inizio = max(inizio, ultimo - timedelta(days=7 * (MASSIMO_SETTIMANE - 1)))
    creati: list[date] = []
    lunedi = inizio
    while lunedi <= ultimo:
        percorso = cartella / f"Report {lunedi.isoformat()}.pdf"
        scrivi_pdf(report_settimana(conn, lunedi), percorso)
        with conn:
            conn.execute("INSERT OR REPLACE INTO report (lunedi, creato_il, percorso_pdf) VALUES (?, ?, ?)",
                         (lunedi.isoformat(), datetime.now().isoformat(timespec="seconds"), str(percorso)))
        creati.append(lunedi)
        lunedi += timedelta(days=7)
    return creati


class _Documento:
    """FPDF con i caratteri di Windows e qualche riga già pronta (testo, riga a due colonne, barre, tabella)."""

    def __init__(self, titolo: str) -> None:
        self.pdf = FPDF(format="A4")
        self.pdf.set_title(titolo)
        self.pdf.set_creator("Portafoglio")
        self.pdf.add_font("Testo", "", str(_primo_esistente(_FONT)))
        self.pdf.add_font("Testo", "B", str(_primo_esistente(_FONT_GRASSETTO)))
        self.pdf.set_margins(18, 18, 18)
        self.pdf.set_auto_page_break(True, margin=18)
        self.pdf.add_page()
        self.larghezza = self.pdf.w - 36

    def testo(self, t: str, dim: float = 11, stile: str = "", colore: tuple[int, int, int] = _INCHIOSTRO, alt: float = 6) -> None:
        self.pdf.set_font("Testo", stile, dim)
        self.pdf.set_text_color(*colore)
        self.pdf.multi_cell(self.larghezza, alt, t, new_x="LMARGIN", new_y="NEXT")

    def riga(self, sinistra: str, destra: str, stile: str = "") -> None:
        self.pdf.set_font("Testo", stile, 11)
        self.pdf.set_text_color(*_INCHIOSTRO)
        self.pdf.cell(self.larghezza * 0.7, 7, sinistra)
        self.pdf.cell(self.larghezza * 0.3, 7, destra, align="R", new_x="LMARGIN", new_y="NEXT")

    def sezione(self, t: str) -> None:
        if self.pdf.get_y() > self.pdf.h - 60:
            self.pdf.add_page()
        self.pdf.ln(4)
        self.pdf.set_draw_color(*_LINEA)
        self.pdf.line(18, self.pdf.get_y(), 18 + self.larghezza, self.pdf.get_y())
        self.pdf.ln(3)
        self.testo(t, 13, "B", alt=8)

    def barre(self, voci: list[tuple[str, int, str]]) -> None:
        massimo = max([v for _, v, _ in voci] or [1]) or 1
        for etichetta, valore, colore in voci:
            self.riga(etichetta, scrivi_importo(valore))
            self.pdf.set_fill_color(238, 240, 243)
            self.pdf.rect(18, self.pdf.get_y(), self.larghezza, 2.5, style="F")
            self.pdf.set_fill_color(*_rgb(colore))
            self.pdf.rect(18, self.pdf.get_y(), max(1.0, self.larghezza * valore / massimo), 2.5, style="F")
            self.pdf.ln(5)

    def tabella(self, intestazione: list[str], righe: list[list[str]], larghezze: list[float], allinea: str) -> None:
        colonne = [self.larghezza * w for w in larghezze]

        def scrivi(valori: list[str], stile: str, colore: tuple[int, int, int]) -> None:
            self.pdf.set_font("Testo", stile, 8.5)
            self.pdf.set_text_color(*colore)
            for valore, larga, a in zip(valori, colonne, allinea, strict=True):
                # una riga sola: i testi lunghi si accorciano invece di rompere la tabella
                testo = valore
                while testo and self.pdf.get_string_width(testo) > larga - 2:
                    testo = testo[:-2] + "…"
                self.pdf.cell(larga, 5.5, testo, align="R" if a == "R" else "L")
            self.pdf.ln(5.5)

        scrivi(intestazione, "B", _GRIGIO)
        for r in righe:
            if self.pdf.get_y() > self.pdf.h - 25:
                self.pdf.add_page()
                scrivi(intestazione, "B", _GRIGIO)
            scrivi(r, "", _INCHIOSTRO)

    def salva(self, percorso: Path) -> None:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        self.pdf.output(str(percorso))


def scrivi_pdf_esportazione(dati: dict[str, Any], percorso: Path) -> None:
    """PDF da leggere o stampare con le parti scelte (dati da esportazioni.raccogli)."""
    mesi = [m["mese"] for m in dati["mesi"]]
    parti = set(dati["parti"])
    doc = _Documento(f"Esportazione {' '.join(dict.fromkeys([mesi[0], mesi[-1]]))}")
    doc.testo(f"Creato il {datetime.now():%d/%m/%Y alle %H:%M} da Portafoglio, solo con i dati di questo PC", 9, colore=_GRIGIO)
    doc.testo(" – ".join(dict.fromkeys([dati["mesi"][0]["nome"], dati["mesi"][-1]["nome"]])), 20, "B", alt=10)
    for mese in dati["mesi"]:
        if "riepilogo" in parti or "grafici" in parti:
            doc.sezione(mese["nome"])
        if "riepilogo" in parti:
            doc.riga("Entrate", scrivi_importo(mese["entrate"]))
            doc.riga("Uscite", scrivi_importo(mese["uscite"]))
            doc.riga("Differenza", scrivi_importo(mese["differenza"]), "B")
            if "grafici" not in parti:
                for c in mese["per_categoria"]:
                    doc.riga(f"   {c['nome']}", scrivi_importo(c["uscite"]))
        if "grafici" in parti:
            doc.testo("Uscite per categoria", 11, "B", alt=8)
            doc.barre([(c["nome"], c["uscite"], c["colore"]) for c in mese["per_categoria"]])
            doc.testo("Uscite per settimana", 11, "B", alt=8)
            doc.barre([(_periodo(s["inizio"], s["fine"]), s["uscite"], "#475569") for s in mese["per_settimana"]])
        if "movimenti" in parti:
            doc.sezione(f"{mese['nome']}: movimenti")
            if not mese["movimenti"]:
                doc.testo("Nessun movimento.", 10, colore=_GRIGIO)
            righe = [[f"{m['data'][8:10]}/{m['data'][5:7]}",
                      m["descrizione"] + (f" · {', '.join(m['articoli'])}" if m["articoli"] else ""),
                      m["categoria"], m["conto"], scrivi_importo(m["importo"])] for m in mese["movimenti"]]
            if righe:
                doc.tabella(["Data", "Descrizione", "Categoria", "Conto", "Importo"], righe, [0.09, 0.45, 0.2, 0.12, 0.14], "LLLLR")
    if "acquisti" in parti:
        doc.sezione("Acquisti online")
        righe = [[f"{a['data'][8:10]}/{a['data'][5:7]}", a["negozio"], ", ".join(a["articoli"]), a["conto"] or "non abbinato",
                  scrivi_importo(a["totale"])] for a in dati["acquisti"]]
        if righe:
            doc.tabella(["Data", "Negozio", "Articoli", "Pagato con", "Totale"], righe, [0.09, 0.2, 0.43, 0.14, 0.14], "LLLLR")
        else:
            doc.testo("Nessun acquisto online in questi mesi.", 10, colore=_GRIGIO)
    if "categorie" in parti:
        doc.sezione("Categorie e regole")
        for c in dati["categorie"]:
            doc.testo(f"{c['nome']}: {', '.join(c['regole']) or 'nessuna regola'}", 10, alt=5)
    doc.testo("Trasferimenti tra i tuoi conti e conti di risparmio non sono contati tra entrate e uscite.", 8, colore=_GRIGIO, alt=4)
    doc.salva(percorso)
