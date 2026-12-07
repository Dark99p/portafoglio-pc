import openpyxl
import pytest
from aiuti import cliente

from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo
from portafoglio.web import crea_app


@pytest.fixture
def client(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella_esportazioni=tmp_path / "Esportazioni")
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def test_mesi_da_esportare(client):
    assert client.get("/api/esporta/mesi").json()[:2] == [{"mese": "2026-10", "nome": "Ottobre 2026"},
                                                          {"mese": "2026-09", "nome": "Settembre 2026"}]


@pytest.mark.parametrize(("formato", "inizio", "tipo"), [
    ("pdf", b"%PDF-", "application/pdf"),
    ("xlsx", b"PK", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("ods", b"PK", "application/vnd.oasis.opendocument.spreadsheet"),
    ("csv", b"\xef\xbb\xbf", "text/csv"),
])
def test_esporta_in_ogni_formato(client, tmp_path, formato, inizio, tipo):
    fatto = client.post("/api/esporta", json={"mesi": ["2026-10", "2026-09"], "parti": ["riepilogo", "movimenti"], "formato": formato})
    assert fatto.status_code == 200
    nome = fatto.json()["nome"]
    assert nome == f"Portafoglio 2026-09_2026-10.{formato}"
    assert (tmp_path / "Esportazioni" / nome).is_file()
    file = client.get("/api/esporta/file", params={"nome": nome})
    assert file.status_code == 200 and file.content.startswith(inizio) and file.headers["content-type"].startswith(tipo)


def test_csv_solo_movimenti_anche_se_chiedi_altro(client, tmp_path):
    nome = client.post("/api/esporta", json={"mesi": ["2026-10"], "parti": ["riepilogo"], "formato": "csv"}).json()["nome"]
    righe = (tmp_path / "Esportazioni" / nome).read_text(encoding="utf-8-sig").splitlines()
    assert righe[0].startswith("Data;Conto") and len(righe) > 10


def test_excel_con_i_fogli_scelti(client, tmp_path):
    nome = client.post("/api/esporta", json={"mesi": ["2026-10"], "parti": ["movimenti", "acquisti"], "formato": "xlsx"}).json()["nome"]
    assert openpyxl.load_workbook(tmp_path / "Esportazioni" / nome).sheetnames == ["Ottobre 2026", "Acquisti online"]


@pytest.mark.parametrize("corpo", [
    {"mesi": [], "parti": ["riepilogo"], "formato": "pdf"},
    {"mesi": ["2026-10"], "parti": [], "formato": "pdf"},
    {"mesi": ["2026-10"], "parti": ["riepilogo"], "formato": "gsheet"},  # Google Fogli: spento (dati fuori dal PC)
    {"mesi": ["../../x"], "parti": ["riepilogo"], "formato": "pdf"},
    {"mesi": ["2026-10"], "parti": ["password"], "formato": "pdf"},
])
def test_richieste_rifiutate(client, corpo):
    assert client.post("/api/esporta", json=corpo).status_code == 422


@pytest.mark.parametrize("nome", ["../s.db", r"..\s.db", r"C:\Windows\win.ini", "inesistente.pdf", "s.db"])
def test_si_scaricano_solo_le_esportazioni(client, nome):
    assert client.get("/api/esporta/file", params={"nome": nome}).status_code == 404


def test_csrf(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    grezzo = cliente(crea_app(lambda: apri_database(tmp_path / "s.db", "k")), base_url="http://127.0.0.1")
    assert grezzo.post("/api/esporta", json={"mesi": ["2026-10"], "parti": ["riepilogo"], "formato": "pdf"}).status_code == 403
