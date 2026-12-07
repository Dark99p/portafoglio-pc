from pathlib import Path

import openpyxl
import pytest

from portafoglio.lettori import FormatoNonRiconosciuto, MovimentoGrezzo, leggi_file

FILE = Path(__file__).parent / "file"


def test_revolut_csv_solo_completati():
    banca, movimenti = leggi_file(FILE / "revolut.csv")
    assert banca == "revolut"
    assert len(movimenti) == 3
    assert movimenti[0] == MovimentoGrezzo("2026-10-22", "Amazon", -2799)
    assert movimenti[2] == MovimentoGrezzo("2026-10-16", "Top-up by *4821", 20000)


def test_revolut_xlsx_uguale_al_csv(tmp_path):
    righe = (FILE / "revolut.csv").read_text(encoding="utf-8").splitlines()
    libro = openpyxl.Workbook()
    foglio = libro.active
    assert foglio is not None
    for riga in righe:
        foglio.append(riga.split(","))
    libro.save(tmp_path / "estratto.xlsx")
    assert leggi_file(tmp_path / "estratto.xlsx") == leggi_file(FILE / "revolut.csv")


def test_unicredit_csv():
    banca, movimenti = leggi_file(FILE / "unicredit.csv")
    assert banca == "unicredit"
    assert movimenti[0] == MovimentoGrezzo("2026-10-22", "PAGAMENTO POS ESSELUNGA; MILANO", -3460)
    assert movimenti[2].importo_cent == 95000


@pytest.mark.parametrize(("nome", "contenuto"), [("vuoto.csv", b""), ("testo.csv", b"ciao,come,stai\n1,2,3\n"), ("estratto.pdf", b"%PDF-1.7")])
def test_formato_non_riconosciuto(tmp_path, nome, contenuto):
    (tmp_path / nome).write_bytes(contenuto)
    with pytest.raises(FormatoNonRiconosciuto):
        leggi_file(tmp_path / nome)


def test_date_impossibili_scartate(tmp_path):
    from portafoglio.lettori import leggi_file_dettagli

    uc = tmp_path / "uc.csv"
    uc.write_text(
        "Data Registrazione;Data Valuta;Descrizione;Importo (EUR)\n31/02/2026;31/02/2026;FALSA;-1,00\n22/10/2026;22/10/2026;VERA;-2,00\n",
        encoding="utf-8",
    )
    letto = leggi_file_dettagli(uc)
    assert [m.descrizione for m in letto.movimenti] == ["VERA"]
    assert letto.scartate == 1
    rv = tmp_path / "rv.csv"
    rv.write_text(
        "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
        "CARD_PAYMENT,Current,2026-10-21 18:02:11,,Senza data,-1.00,0.00,EUR,COMPLETED,1.00\n"
        "CARD_PAYMENT,Current,2026-10-21 18:02:11,2026-13-40 10:00:00,Data assurda,-1.00,0.00,EUR,COMPLETED,1.00\n",
        encoding="utf-8",
    )
    letto = leggi_file_dettagli(rv)
    assert (len(letto.movimenti), letto.scartate) == (0, 2)


def test_zip_che_non_e_excel(tmp_path):
    import zipfile

    falso = tmp_path / "estratto.xlsx"
    with zipfile.ZipFile(falso, "w") as z:
        z.writestr("leggimi.txt", "non sono un foglio di calcolo")
    with pytest.raises(FormatoNonRiconosciuto):
        leggi_file(falso)
    (tmp_path / "rotto.xlsx").write_bytes(b"PK\x03\x04 rotto")
    with pytest.raises(FormatoNonRiconosciuto):
        leggi_file(tmp_path / "rotto.xlsx")


@pytest.mark.parametrize("valore", ["Infinity", "-Infinity", "1e999", "NaN", "99999999999999999999"])
def test_importi_impossibili_si_rifiutano(valore):
    # revisione 1/11: «Infinity» dava OverflowError (non ValueError): l'importazione si fermava con un errore 500
    from portafoglio.lettori import _centesimi_col_punto
    from portafoglio.soldi import ImportoNonValido

    with pytest.raises(ImportoNonValido):
        _centesimi_col_punto(valore)
