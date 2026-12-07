import os

import pytest

from portafoglio import scrittura
from portafoglio.scrittura import scrivi_atomico


def test_scrive_e_sostituisce(tmp_path):
    f = tmp_path / "chiavi.json"
    f.write_bytes(b"vecchio")
    scrivi_atomico(f, b"nuovo")
    assert f.read_bytes() == b"nuovo"
    assert os.listdir(tmp_path) == ["chiavi.json"]


def test_i_dati_vanno_sul_disco_prima_dello_scambio(tmp_path, monkeypatch):
    # senza fsync, dopo un blackout NTFS può tenere lo scambio ma non i dati: chiavi.json vuoto = database perso
    ordine = []
    monkeypatch.setattr(scrittura.os, "fsync", lambda fd: ordine.append("fsync"))
    vero_replace = os.replace
    monkeypatch.setattr(scrittura.os, "replace", lambda a, b: (ordine.append("replace"), vero_replace(a, b)))
    scrivi_atomico(tmp_path / "f", b"x")
    assert ordine == ["fsync", "replace"]


def test_un_errore_lascia_il_file_vecchio_e_nessun_temporaneo(tmp_path, monkeypatch):
    f = tmp_path / "chiavi.json"
    f.write_bytes(b"vecchio")

    def rotto(a, b):
        raise OSError("disco pieno")

    monkeypatch.setattr(scrittura.os, "replace", rotto)
    with pytest.raises(OSError):
        scrivi_atomico(f, b"nuovo")
    assert f.read_bytes() == b"vecchio"
    assert os.listdir(tmp_path) == ["chiavi.json"]


def test_il_temporaneo_e_nascosto_e_finisce_in_tmp(tmp_path, monkeypatch):
    # Syncthing ignora «(?d).*.tmp» (vedi syncthing.py): il file a metà non deve partire verso il telefono
    visti = []
    vero_replace = os.replace
    monkeypatch.setattr(scrittura.os, "replace", lambda a, b: (visti.append(os.path.basename(a)), vero_replace(a, b)))
    scrivi_atomico(tmp_path / "dal-pc.portafoglio", b"x")
    assert visti[0].startswith(".") and visti[0].endswith(".tmp")


def test_crea_la_cartella(tmp_path):
    scrivi_atomico(tmp_path / "nuova" / "f", b"x")
    assert (tmp_path / "nuova" / "f").read_bytes() == b"x"
