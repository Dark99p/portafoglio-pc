"""Revisione 1/11: i programmi di Windows si lanciano dal loro percorso fisso, mai cercandoli nel PATH.

Un powershell.exe o uno schtasks.exe messo in una cartella che viene prima nel PATH verrebbe eseguito
dall'aggiornamento notturno o dalla scheda Aggiornamenti.
"""

import os

from portafoglio import notturno, pianificazione


def _registra(monkeypatch, modulo):
    chiamate = []

    class Esito:
        returncode, stdout = 1, b""

    monkeypatch.setattr(modulo.subprocess, "run", lambda args, **k: (chiamate.append(args), Esito())[1])
    return chiamate


def test_la_notifica_usa_powershell_di_system32(monkeypatch):
    chiamate = _registra(monkeypatch, notturno)
    notturno.notifica_windows("Portafoglio", "prova")
    assert os.path.isabs(chiamate[0][0]) and chiamate[0][0].lower().endswith(r"system32\windowspowershell\v1.0\powershell.exe")


def test_la_pianificazione_usa_schtasks_e_powershell_di_system32(monkeypatch):
    chiamate = _registra(monkeypatch, pianificazione)
    pianificazione.leggi_pianificazione()
    try:
        pianificazione.esegui_pianifica("Monday", "03:00")
    except RuntimeError:
        pass
    assert [os.path.isabs(c[0]) for c in chiamate] == [True, True]
    assert chiamate[0][0].lower().endswith(r"system32\schtasks.exe")
