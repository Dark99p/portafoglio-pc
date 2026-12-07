from portafoglio.cartelle import cartella_dati


def test_cartella_da_variabile(monkeypatch, tmp_path):
    destinazione = tmp_path / "d"
    monkeypatch.setenv("PORTAFOGLIO_DATI", str(destinazione))
    assert cartella_dati() == destinazione
    assert destinazione.is_dir()


def test_cartella_predefinita_fuori_dal_progetto(monkeypatch, tmp_path):
    monkeypatch.delenv("PORTAFOGLIO_DATI", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    percorso = cartella_dati()
    assert percorso.name == "Portafoglio"
    assert percorso.parent == tmp_path  # dentro LOCALAPPDATA, non nella cartella del progetto


def test_cartella_dei_report(monkeypatch, tmp_path):
    from portafoglio.cartelle import cartella_report

    monkeypatch.setenv("PORTAFOGLIO_REPORT", str(tmp_path / "r"))
    assert cartella_report() == tmp_path / "r"
    monkeypatch.delenv("PORTAFOGLIO_REPORT")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert cartella_report() == tmp_path / "Documents" / "Portafoglio" / "Report"
