import io
import zipfile

import pytest
from defusedxml import ElementTree  # XML generato dall'app, ma comunque letto in modo sicuro

from portafoglio.formati import scrivi_csv, scrivi_ods

DATI = {
    "parti": ["categorie", "movimenti", "riepilogo"],
    "mesi": [{
        "mese": "2026-10", "nome": "Ottobre 2026", "entrate": 95000, "uscite": 12550, "differenza": 82450,
        "per_categoria": [{"nome": "Spesa alimentare", "colore": "#eb6834", "uscite": 12550}],
        "per_settimana": [{"inizio": "2026-10-01", "fine": "2026-10-04", "uscite": 12550}],
        "movimenti": [
            {"data": "2026-10-03", "conto": "Revolut", "descrizione": "Esselunga; Milano", "articoli": [], "categoria": "Spesa alimentare", "importo": -12550},
            {"data": "2026-10-10", "conto": "Buddy Bank", "descrizione": "=1+1", "articoli": ["@SUM(A1)", "Felpa"], "categoria": "Entrate", "importo": 95000},
        ],
    }],
    "acquisti": [],
    "categorie": [{"nome": "Spesa alimentare", "colore": "#eb6834", "regole": ["Esselunga", "Coop"]}],
}
NS = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
      "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}


def test_csv_per_excel_italiano_e_senza_formule(tmp_path):
    percorso = tmp_path / "e.csv"
    scrivi_csv(DATI, percorso)
    grezzo = percorso.read_bytes()
    assert grezzo.startswith(b"\xef\xbb\xbf")  # BOM: Excel riconosce l'UTF-8
    righe = grezzo.decode("utf-8-sig").splitlines()
    assert righe[0] == "Data;Conto;Descrizione;Articoli;Categoria;Importo (EUR)"
    assert righe[1] == '03/10/2026;Revolut;"Esselunga; Milano";;Spesa alimentare;-125,50'
    assert righe[2] == "10/10/2026;Buddy Bank;'=1+1;'@SUM(A1) · Felpa;Entrate;950,00"


def _celle(contenuto: bytes, foglio: str) -> list[list[str]]:
    radice = ElementTree.fromstring(contenuto)
    tabella = next(t for t in radice.iter(f"{{{NS['table']}}}table") if t.get(f"{{{NS['table']}}}name") == foglio)
    righe = []
    for riga in tabella.iter(f"{{{NS['table']}}}table-row"):
        righe.append(["".join(p.itertext()) for p in riga.iter(f"{{{NS['table']}}}table-cell")])
    return righe


def test_ods_valido_e_testi_come_testo(tmp_path):
    percorso = tmp_path / "e.ods"
    scrivi_ods(DATI, percorso)
    with zipfile.ZipFile(percorso) as z:
        nomi = z.namelist()
        assert nomi[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/vnd.oasis.opendocument.spreadsheet"
        assert "META-INF/manifest.xml" in nomi
        contenuto = z.read("content.xml")
    assert _celle(contenuto, "Riepilogo")[1] == ["Ottobre 2026", "950,00 €", "125,50 €", "824,50 €"]
    movimenti = _celle(contenuto, "Ottobre 2026")
    assert movimenti[2][:3] == ["10/10/2026", "Buddy Bank", "=1+1"]
    assert b'office:value-type="string"' in contenuto and b"table:formula" not in contenuto
    assert _celle(contenuto, "Categorie e regole")[1] == ["Spesa alimentare", "Esselunga, Coop"]


def test_ods_importi_numerici(tmp_path):
    percorso = tmp_path / "e.ods"
    scrivi_ods(DATI, percorso)
    contenuto = zipfile.ZipFile(percorso).read("content.xml").decode()
    assert 'office:value-type="currency" office:currency="EUR" office:value="-125.5"' in contenuto


@pytest.mark.parametrize("nome", ["Ottobre 2026/?*[]:x" * 3])
def test_nome_del_foglio_ripulito(tmp_path, nome):
    dati = {**DATI, "mesi": [{**DATI["mesi"][0], "nome": nome}]}
    scrivi_ods(dati, tmp_path / "e.ods")
    contenuto = io.BytesIO(zipfile.ZipFile(tmp_path / "e.ods").read("content.xml"))
    nomi = [t.get(f"{{{NS['table']}}}name") or "" for t in ElementTree.parse(contenuto).iter(f"{{{NS['table']}}}table")]
    assert all(len(n) <= 31 and not set(n) & set("/\\?*[]:") for n in nomi)


def test_excel_un_foglio_per_mese_grafici_e_nessuna_formula(tmp_path):
    import openpyxl

    from portafoglio.formati import scrivi_xlsx

    percorso = tmp_path / "e.xlsx"
    scrivi_xlsx({**DATI, "parti": [*DATI["parti"], "grafici"]}, percorso)
    libro = openpyxl.load_workbook(percorso)
    assert libro.sheetnames == ["Riepilogo", "Ottobre 2026", "Categorie e regole", "Grafici"]
    mese = libro["Ottobre 2026"]
    assert mese["C3"].value == "=1+1" and mese["C3"].data_type == "s"  # testo, non formula
    assert mese["D3"].value == "@SUM(A1) · Felpa" and mese["D3"].data_type == "s"
    assert mese["F2"].value == -125.5 and "€" in mese["F2"].number_format
    assert all(c.data_type != "f" for foglio in libro for riga in foglio.iter_rows() for c in riga)
    assert len(libro["Grafici"]._charts) == 2  # pyright: ignore[reportAttributeAccessIssue]  (2 grafici per mese)


def test_ods_importi_con_formato_euro(tmp_path):
    percorso = tmp_path / "e.ods"
    scrivi_ods(DATI, percorso)
    contenuto = zipfile.ZipFile(percorso).read("content.xml").decode()
    assert "<number:currency-style" in contenuto and "<number:currency-symbol" in contenuto
    assert 'table:style-name="euro" office:value-type="currency"' in contenuto  # ogni importo usa il formato in euro
