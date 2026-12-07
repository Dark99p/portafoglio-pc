import pytest
from pathlib import Path


@pytest.fixture(autouse=True)
def report_in_cartella_di_prova(tmp_path, monkeypatch):
    """Nessun test scrive mai nella cartella Documenti vera: i PDF finiscono nella cartella temporanea del test."""
    monkeypatch.setenv("PORTAFOGLIO_REPORT", str(tmp_path / "Report-di-prova"))
    monkeypatch.setenv("PORTAFOGLIO_ESPORTAZIONI", str(tmp_path / "Esportazioni-di-prova"))
    monkeypatch.setenv("PORTAFOGLIO_BACKUP", str(tmp_path / "Backup-di-prova"))  # mai su D: durante i test
    monkeypatch.setenv("PORTAFOGLIO_EB_AMBIENTE", "sandbox")  # i test non parlano mai con le banche vere


DATI_DI_PROVA = str(Path(__file__).parent / "file")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Versione pubblica senza i file di esempio (tests/file): i test che li leggono vengono saltati."""
    rapporto = (yield).get_result()
    if call.excinfo and call.excinfo.errisinstance(FileNotFoundError) and str(getattr(call.excinfo.value, "filename", "")).startswith(DATI_DI_PROVA):
        rapporto.outcome = "skipped"
        rapporto.longrepr = (str(item.path), item.location[1] or 0, "Skipped: dati di prova non pubblicati")
