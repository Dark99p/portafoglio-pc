"""Scrittura dei file esportati: CSV e LibreOffice (.ods). Excel e PDF in esporta_xlsx / esporta_pdf.

Descrizioni e articoli arrivano da banche ed email: nessun testo deve mai diventare una formula (CSV injection).
"""

import csv
import io
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from portafoglio.soldi import scrivi_importo

_PERICOLOSI = ("=", "+", "-", "@", "\t", "\r", "\n")
_NON_AMMESSI_NEI_FOGLI = re.compile(r"[\[\]:*?/\\]")


def testo_sicuro(valore: str) -> str:
    """Un testo che inizia come una formula prende un apostrofo davanti (Excel, LibreOffice e CSV non lo eseguono)."""
    return "'" + valore if valore.startswith(_PERICOLOSI) else valore


def data_italiana(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def numero_italiano(centesimi: int) -> str:
    """-12550 -> "-125,50" (senza separatore delle migliaia: i programmi lo leggono come numero)."""
    segno = "-" if centesimi < 0 else ""
    return f"{segno}{abs(centesimi) // 100},{abs(centesimi) % 100:02d}"


def nome_foglio(nome: str, usati: set[str]) -> str:
    """Nome valido per un foglio (massimo 31 caratteri, senza [ ] : * ? / \\) e non ripetuto."""
    base = _NON_AMMESSI_NEI_FOGLI.sub(" ", nome).strip()[:31] or "Foglio"
    candidato, n = base, 2
    while candidato in usati:
        candidato = f"{base[:27]} ({n})"
        n += 1
    usati.add(candidato)
    return candidato


def righe_movimenti(dati: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for mese in dati["mesi"] for m in mese["movimenti"]]


def scrivi_csv(dati: dict[str, Any], percorso: Path) -> None:
    """Solo i movimenti, per altri programmi: ; come separatore, virgola decimale, UTF-8 con BOM (Excel italiano)."""
    testo = io.StringIO()
    scrittore = csv.writer(testo, delimiter=";", lineterminator="\r\n")
    scrittore.writerow(["Data", "Conto", "Descrizione", "Articoli", "Categoria", "Importo (EUR)"])
    for m in righe_movimenti(dati):
        scrittore.writerow([
            data_italiana(m["data"]), testo_sicuro(m["conto"]), testo_sicuro(m["descrizione"]),
            testo_sicuro(" · ".join(m["articoli"])), testo_sicuro(m["categoria"]), numero_italiano(m["importo"]),
        ])
    percorso.write_bytes(b"\xef\xbb\xbf" + testo.getvalue().encode("utf-8"))


# ---- LibreOffice (.ods): OpenDocument scritto a mano, solo tabelle ----

def _cella_testo(valore: str) -> str:
    # value-type "string": LibreOffice non lo interpreta mai come formula
    return f'<table:table-cell office:value-type="string"><text:p>{escape(valore)}</text:p></table:table-cell>'


def _cella_euro(centesimi: int) -> str:
    valore = centesimi / 100 if centesimi % 100 else centesimi // 100
    return (f'<table:table-cell table:style-name="euro" office:value-type="currency" office:currency="EUR" office:value="{valore}">'
            f"<text:p>{escape(scrivi_importo(centesimi))}</text:p></table:table-cell>")


def _tabella(nome: str, righe: list[list[str]]) -> str:
    corpo = "".join(f"<table:table-row>{''.join(r)}</table:table-row>" for r in righe)
    return f"<table:table table:name={quoteattr(nome)}>{corpo}</table:table>"


def fogli(dati: dict[str, Any]) -> list[tuple[str, list[list[Any]]]]:
    """I fogli di calcolo con i loro valori (int = centesimi, str = testo), uguali per ODS ed Excel."""
    usati: set[str] = set()
    risultato: list[tuple[str, list[list[Any]]]] = []
    parti = set(dati["parti"])
    if "riepilogo" in parti:
        righe: list[list[Any]] = [["Mese", "Entrate", "Uscite", "Differenza"]]
        righe += [[m["nome"], m["entrate"], m["uscite"], m["differenza"]] for m in dati["mesi"]]
        for m in dati["mesi"]:
            righe += [[], [f"{m['nome']}: uscite per categoria", "Uscite"]]
            righe += [[c["nome"], c["uscite"]] for c in m["per_categoria"]]
        risultato.append((nome_foglio("Riepilogo", usati), righe))
    if "movimenti" in parti:
        for m in dati["mesi"]:
            righe = [["Data", "Conto", "Descrizione", "Articoli", "Categoria", "Importo"]]
            righe += [[data_italiana(x["data"]), x["conto"], x["descrizione"], " · ".join(x["articoli"]), x["categoria"], x["importo"]]
                      for x in m["movimenti"]] or [["Nessun movimento"]]
            risultato.append((nome_foglio(m["nome"], usati), righe))
    if "acquisti" in parti:
        righe = [["Data", "Negozio", "Articoli", "Totale", "Pagato con"]]
        righe += [[data_italiana(a["data"]), a["negozio"], ", ".join(a["articoli"]), a["totale"], a["conto"] or "non abbinato"]
                  for a in dati["acquisti"]] or [["Nessun acquisto online"]]
        risultato.append((nome_foglio("Acquisti online", usati), righe))
    if "categorie" in parti:
        righe = [["Categoria", "Regole (la descrizione contiene…)"]]
        righe += [[c["nome"], ", ".join(c["regole"])] for c in dati["categorie"]]
        risultato.append((nome_foglio("Categorie e regole", usati), righe))
    return risultato


def scrivi_ods(dati: dict[str, Any], percorso: Path) -> None:
    tabelle = "".join(
        _tabella(nome, [[_cella_euro(v) if isinstance(v, int) else _cella_testo(str(v)) for v in riga] for riga in righe])
        for nome, righe in fogli(dati)
    )
    contenuto = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"'
        ' xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0" office:version="1.2">'
        # formato "1.234,56 €" per gli importi: senza, i programmi mostrano solo il numero
        "<office:automatic-styles>"
        '<number:currency-style style:name="N_euro" number:language="it" number:country="IT">'
        '<number:number number:decimal-places="2" number:min-decimal-places="2" number:min-integer-digits="1" number:grouping="true"/>'
        '<number:text> </number:text><number:currency-symbol number:language="it" number:country="IT">€</number:currency-symbol>'
        "</number:currency-style>"
        '<style:style style:name="euro" style:family="table-cell" style:data-style-name="N_euro"/>'
        "</office:automatic-styles>"
        f"<office:body><office:spreadsheet>{tabelle}</office:spreadsheet></office:body></office:document-content>"
    )
    manifesto = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        "</manifest:manifest>"
    )
    with zipfile.ZipFile(percorso, "w") as z:
        # "mimetype" per primo e non compresso: è così che i programmi riconoscono il formato
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml", manifesto, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("content.xml", contenuto, compress_type=zipfile.ZIP_DEFLATED)


# ---- Excel (.xlsx) con openpyxl: un foglio per mese, riepilogo, grafici veri ----

_FORMATO_EURO = '#,##0.00 "€"'


def _scrivi_valore(cella: Any, valore: Any) -> None:
    if isinstance(valore, int):
        cella.value = valore / 100
        cella.number_format = _FORMATO_EURO
    else:
        cella.value = str(valore)
        cella.data_type = "s"  # openpyxl tratterebbe "=..." come formula: qui resta sempre testo


def scrivi_xlsx(dati: dict[str, Any], percorso: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font

    libro = Workbook()
    libro.remove(libro.active)  # type: ignore[arg-type]
    for nome, righe in fogli(dati):
        foglio = libro.create_sheet(nome)
        for r, riga in enumerate(righe, start=1):
            for c, valore in enumerate(riga, start=1):
                _scrivi_valore(foglio.cell(row=r, column=c), valore)
        for cella in foglio[1]:
            cella.font = Font(bold=True)
        for colonna, larghezza in zip("ABCDEF", (14, 16, 40, 30, 22, 14), strict=True):
            foglio.column_dimensions[colonna].width = larghezza
    if "grafici" in dati["parti"]:
        foglio = libro.create_sheet("Grafici")
        riga = 1
        for mese in dati["mesi"]:
            for titolo, valori in (
                (f"{mese['nome']}: uscite per categoria", [(c["nome"], c["uscite"]) for c in mese["per_categoria"]]),
                (f"{mese['nome']}: uscite per settimana",
                 [(f"{s['inizio'][8:10]}-{s['fine'][8:10]}/{s['fine'][5:7]}", s["uscite"]) for s in mese["per_settimana"]]),
            ):
                _scrivi_valore(foglio.cell(row=riga, column=1), titolo)
                _scrivi_valore(foglio.cell(row=riga, column=2), "Uscite")
                for i, (etichetta, valore) in enumerate(valori, start=1):
                    _scrivi_valore(foglio.cell(row=riga + i, column=1), etichetta)
                    _scrivi_valore(foglio.cell(row=riga + i, column=2), valore)
                grafico = BarChart()
                grafico.title = titolo
                grafico.legend = None
                grafico.y_axis.numFmt = _FORMATO_EURO
                fine = riga + max(1, len(valori))
                grafico.add_data(Reference(foglio, min_col=2, min_row=riga, max_row=fine), titles_from_data=True)
                grafico.set_categories(Reference(foglio, min_col=1, min_row=riga + 1, max_row=fine))
                foglio.add_chart(grafico, f"D{riga}")
                riga = fine + 16  # spazio per il grafico
    libro.save(percorso)
