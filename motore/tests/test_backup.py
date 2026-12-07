import os
import zipfile
from datetime import datetime, timedelta

import pytest

from portafoglio import cassaforte
from portafoglio.backup import (
    ErroreBackup,
    cartella_backup,
    crea_backup,
    elenco_backup,
    permessi_sicuri,
    ripristina,
    serve_un_backup,
)
from portafoglio.database import ChiaveErrata, apri_database

PW = "Casa#2026xyz"


@pytest.fixture(autouse=True)
def argon_veloce(monkeypatch):
    monkeypatch.setattr(cassaforte, "PARAMETRI_ARGON2", {"time_cost": 1, "memory_cost": 8, "parallelism": 1})


@pytest.fixture
def app_vera(tmp_path):
    dati = tmp_path / "dati"
    dati.mkdir()
    chiave, _ = cassaforte.crea(dati / "chiavi.json", PW)
    conn = apri_database(dati / "portafoglio.db", chiave)
    with conn:
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('bb', 'Buddy Bank', 'x', '#0d9488', '2026-01-01')")
    return dati, chiave, conn


def test_cartella_predefinita_su_d(monkeypatch):
    monkeypatch.delenv("PORTAFOGLIO_BACKUP")
    assert str(cartella_backup()) == r"D:\Backup Portafoglio"


def test_backup_cifrato_che_si_riapre(app_vera, tmp_path):
    dati, chiave, conn = app_vera
    file = crea_backup(conn, chiave, dati, tmp_path / "B", datetime(2026, 10, 26, 21, 30))
    assert file.name == "Portafoglio 2026-10-26 2130.backup"
    with zipfile.ZipFile(file) as z:
        assert sorted(z.namelist()) == ["chiavi.json", "info.json", "portafoglio.db"]
        db = z.read("portafoglio.db")
    assert not db.startswith(b"SQLite format 3")  # cifrato anche nel backup
    copia = tmp_path / "copia.db"
    copia.write_bytes(db)
    assert apri_database(copia, chiave).execute("SELECT banca FROM conti").fetchone() == ("Buddy Bank",)
    with pytest.raises(ChiaveErrata):
        apri_database(copia, os.urandom(32))


def test_si_tengono_gli_ultimi_8(app_vera, tmp_path):
    dati, chiave, conn = app_vera
    inizio = datetime(2026, 1, 5, 3, 0)
    for i in range(11):
        crea_backup(conn, chiave, dati, tmp_path / "B", inizio + timedelta(days=7 * i))
    elenco = elenco_backup(tmp_path / "B")
    assert len(elenco) == 8 and elenco[0]["nome"] == "Portafoglio 2026-03-16 0300.backup"  # dal più recente
    assert all(e["dimensione"] > 0 for e in elenco)


def test_quando_serve_un_backup(app_vera, tmp_path):
    dati, chiave, conn = app_vera
    adesso = datetime(2026, 10, 26, 10, 0)
    assert serve_un_backup(tmp_path / "B", adesso) is True
    crea_backup(conn, chiave, dati, tmp_path / "B", adesso - timedelta(days=3))
    assert serve_un_backup(tmp_path / "B", adesso) is False
    assert serve_un_backup(tmp_path / "B", adesso + timedelta(days=5)) is True  # più di 6 giorni


def test_disco_che_non_c_e(app_vera):
    dati, chiave, conn = app_vera
    with pytest.raises(ErroreBackup, match="non è raggiungibile"):
        crea_backup(conn, chiave, dati, __import__("pathlib").Path("Q:/non/esiste"), datetime(2026, 10, 26))


def test_ripristino_tiene_da_parte_i_file_attuali(app_vera, tmp_path):
    dati, chiave, conn = app_vera
    file = crea_backup(conn, chiave, dati, tmp_path / "B", datetime(2026, 10, 1, 12, 0))
    with conn:
        conn.execute("DELETE FROM conti")
    conn.close()
    ripristina(file, dati, datetime(2026, 10, 26, 22, 0))
    assert apri_database(dati / "portafoglio.db", chiave).execute("SELECT count(*) FROM conti").fetchone() == (1,)
    prima = dati / "prima del ripristino 2026-10-26 2200"
    assert (prima / "portafoglio.db").is_file() and (prima / "chiavi.json").is_file()
    assert apri_database(prima / "portafoglio.db", chiave).execute("SELECT count(*) FROM conti").fetchone() == (0,)


@pytest.mark.parametrize("contenuto", [
    {"chiavi.json": b"{}", "../portafoglio.db": b"x", "info.json": b"{}"},
    {"chiavi.json": b"{}", "portafoglio.db": b"SQLite format 3\x00 in chiaro", "info.json": b"{}"},
    {"chiavi.json": b"{}", "info.json": b"{}"},
    {"chiavi.json": b"{}", "portafoglio.db": b"x" * 100, "info.json": b"{}", "virus.exe": b"MZ"},
])
def test_backup_manomessi_rifiutati(app_vera, tmp_path, contenuto):
    dati, _, conn = app_vera
    conn.close()
    falso = tmp_path / "Portafoglio 2026-10-01 1200.backup"
    with zipfile.ZipFile(falso, "w") as z:
        for nome, dati_file in contenuto.items():
            z.writestr(nome, dati_file)
    originale = (dati / "portafoglio.db").read_bytes()
    with pytest.raises(ErroreBackup):
        ripristina(falso, dati, datetime(2026, 10, 26))
    assert (dati / "portafoglio.db").read_bytes() == originale  # niente toccato


def test_ripristino_non_riporta_la_vecchia_password(app_vera, tmp_path):
    dati, chiave, conn = app_vera
    file = crea_backup(conn, chiave, dati, tmp_path / "B", datetime(2026, 10, 1, 12, 0))
    conn.close()
    cassaforte.cambia_password(dati / "chiavi.json", PW, "Nuova#Password9")
    chiavi_oggi = (dati / "chiavi.json").read_bytes()
    esito = ripristina(file, dati, datetime(2026, 10, 26, 22, 0), chiave_attuale=chiave)
    assert esito["chiavi"] == "attuali"
    assert (dati / "chiavi.json").read_bytes() == chiavi_oggi  # la password resta quella nuova
    with pytest.raises(cassaforte.PasswordErrata):
        cassaforte.apri_con_password(dati / "chiavi.json", PW)
    assert cassaforte.apri_con_password(dati / "chiavi.json", "Nuova#Password9") == chiave


def test_backup_di_un_altra_installazione_tiene_i_tentativi(app_vera, tmp_path):
    import json

    dati, chiave, conn = app_vera
    conn.close()
    altra = tmp_path / "altra"
    altra.mkdir()
    chiave_altra, _ = cassaforte.crea(altra / "chiavi.json", "Altra#Casa2026")
    db_altra = apri_database(altra / "portafoglio.db", chiave_altra)
    file = crea_backup(db_altra, chiave_altra, altra, tmp_path / "B", datetime(2026, 10, 1, 12, 0))
    attuali = json.loads((dati / "chiavi.json").read_text(encoding="utf-8"))
    attuali["errori"] = 3
    (dati / "chiavi.json").write_text(json.dumps(attuali), encoding="utf-8")
    esito = ripristina(file, dati, datetime(2026, 10, 26, 22, 0), chiave_attuale=chiave)
    assert esito["chiavi"] == "del backup"
    ripristinate = json.loads((dati / "chiavi.json").read_text(encoding="utf-8"))
    assert ripristinate["errori"] == 3  # i tentativi sbagliati non si azzerano con un ripristino
    assert cassaforte.apri_con_password(dati / "chiavi.json", "Altra#Casa2026") == chiave_altra


def _sddl(cartella) -> str:
    """I permessi della cartella in SDDL (sigle fisse, non tradotte: AU = utenti autenticati, BU = utenti, SY = sistema)."""
    import subprocess

    comando = f"(Get-Acl -LiteralPath '{cartella}').Sddl"
    return subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(os.name != "nt", reason="permessi di Windows")
def test_la_cartella_dei_backup_e_solo_dell_utente(app_vera, tmp_path):
    r"""Review 26/10, punto 3: D:\ dà Modifica a tutti gli utenti autenticati e la cartella lo ereditava."""
    import subprocess

    dati, chiave, conn = app_vera
    disco = tmp_path / "disco"
    disco.mkdir()
    subprocess.run(["icacls", str(disco), "/grant", "*S-1-5-11:(OI)(CI)M"], capture_output=True, check=True)  # come D:\
    assert ";;;AU)" in _sddl(disco)

    crea_backup(conn, chiave, dati, disco / "Backup Portafoglio", datetime(2026, 10, 27, 10, 0))

    permessi = _sddl(disco / "Backup Portafoglio")
    assert "D:P" in permessi  # niente permessi ereditati dal disco
    assert ";;;AU)" not in permessi and ";;;BU)" not in permessi and ";;;WD)" not in permessi
    assert ";;;SY)" in permessi
    assert len(elenco_backup(disco / "Backup Portafoglio")) == 1  # l'utente ci scrive ancora


IO = "S-1-5-21-11-22-33-1001"


@pytest.mark.parametrize(("sddl", "sicuri"), [
    (f"O:{IO}G:{IO}D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;{IO})", True),
    (f"O:BAG:{IO}D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;{IO})", True),  # creata da un programma amministratore
    ("O:S-1-5-21-11-22-33-1002G:XD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;S-1-5-21-11-22-33-1002)", False),  # di un altro account
    (f"O:{IO}G:{IO}D:AI(A;OICIID;0x1301bf;;;AU)(A;OICIID;FA;;;SY)", False),  # ereditati da D:\
    (f"O:{IO}G:{IO}D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;{IO})(A;OICI;FR;;;BU)", False),  # qualcun altro legge
    (f"O:{IO}G:{IO}", False),  # permessi non leggibili: meglio fermarsi
])
def test_permessi_sicuri(sddl, sicuri):
    assert permessi_sicuri(sddl, IO) is sicuri


def test_se_la_cartella_non_si_protegge_il_backup_si_ferma(app_vera, tmp_path, monkeypatch):
    r"""Un altro account può creare la cartella prima (D:\ lo permette) e restarne proprietario: niente backup lì."""
    import portafoglio.backup as modulo

    dati, chiave, conn = app_vera
    monkeypatch.setattr(modulo, "proteggi_cartella", lambda cartella: None)
    monkeypatch.setattr(modulo, "leggi_permessi", lambda cartella: (IO, "O:S-1-5-21-9-9-9-1002G:XD:PAI(A;OICI;FA;;;S-1-5-21-9-9-9-1002)"))
    with pytest.raises(ErroreBackup, match="non è solo tua"):
        crea_backup(conn, chiave, dati, tmp_path / "presa", datetime(2026, 10, 27, 10, 0))
    assert list((tmp_path / "presa").iterdir()) == []


def test_icacls_dal_suo_percorso_di_windows(monkeypatch, tmp_path):
    """Non dal PATH o dalla cartella corrente, dove un altro programma potrebbe mettere un icacls finto."""
    import portafoglio.backup as modulo

    lanciati: list[list[str]] = []
    monkeypatch.setattr(modulo.os, "name", "nt")
    monkeypatch.setattr(modulo.subprocess, "run", lambda comando, **_: lanciati.append(comando))
    modulo.proteggi_cartella(tmp_path)
    assert lanciati[0][0].lower().endswith(r"\system32\icacls.exe")
    assert os.path.isabs(lanciati[0][0])


@pytest.mark.parametrize(("sddl", "sicuri"), [
    (f"O:{IO}G:{IO}D:AI(A;ID;FA;;;SY)(A;ID;FA;;;{IO})", True),  # un backup: permessi ereditati dalla cartella
    ("O:S-1-5-21-11-22-33-1002G:XD:AI(A;ID;FA;;;SY)(A;ID;FA;;;S-1-5-21-11-22-33-1002)", False),  # messo da un altro
    (f"O:{IO}G:{IO}D:AI(A;ID;FA;;;SY)(A;;FR;;;BU)", False),
])
def test_permessi_sicuri_di_un_file_dentro(sddl, sicuri):
    assert permessi_sicuri(sddl, IO, cartella=False) is sicuri


@pytest.mark.skipif(os.name != "nt", reason="collegamenti di Windows")
def test_la_cartella_dei_backup_non_puo_essere_un_collegamento(app_vera, tmp_path):
    """Una giunzione può essere cambiata tra il controllo e la scrittura: i backup finirebbero altrove."""
    import subprocess

    dati, chiave, conn = app_vera
    vera = tmp_path / "vera"
    vera.mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "giunzione"), str(vera)], capture_output=True, check=True)
    with pytest.raises(ErroreBackup, match="collegamento"):
        crea_backup(conn, chiave, dati, tmp_path / "giunzione", datetime(2026, 10, 27, 10, 0))
    assert list(vera.iterdir()) == []


def test_un_file_gia_presente_non_viene_riusato(app_vera, tmp_path):
    """Il file provvisorio si crea nuovo ed esclusivo: un file messo prima con quel nome resta com'è."""
    dati, chiave, conn = app_vera
    cartella = tmp_path / "b"
    cartella.mkdir()
    piantato = cartella / "Portafoglio 2026-10-27 1000.backup.tmp"
    piantato.write_bytes(b"altrui")
    crea_backup(conn, chiave, dati, cartella, datetime(2026, 10, 27, 10, 0))
    assert piantato.read_bytes() == b"altrui"
    assert len(elenco_backup(cartella)) == 1


def test_un_file_di_un_altro_account_ferma_il_backup(app_vera, tmp_path, monkeypatch):
    import portafoglio.backup as modulo

    dati, chiave, conn = app_vera
    monkeypatch.setattr(modulo, "permessi_del_contenuto",
                        lambda cartella: ["O:S-1-5-21-9-9-9-1002G:XD:AI(A;ID;FA;;;S-1-5-21-9-9-9-1002)"])
    monkeypatch.setattr(modulo, "leggi_permessi", lambda cartella: (IO, f"O:{IO}G:{IO}D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;{IO})"))
    with pytest.raises(ErroreBackup, match="file che non sono tuoi"):
        crea_backup(conn, chiave, dati, tmp_path / "b", datetime(2026, 10, 27, 10, 0))


def test_un_file_illeggibile_non_passa_il_controllo(tmp_path, monkeypatch):
    """Un altro account può negare la lettura dei permessi di un suo file: PowerShell lo salterebbe senza errore."""
    import subprocess

    import portafoglio.backup as modulo

    (tmp_path / "mio.backup").write_bytes(b"x")
    (tmp_path / "altrui.backup").write_bytes(b"x")
    letto = f"O:{IO}G:{IO}D:AI(A;ID;FA;;;SY)(A;ID;FA;;;{IO})"
    monkeypatch.setattr(modulo.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=letto + "\n", stderr=""))
    contenuto = modulo.permessi_del_contenuto(tmp_path)
    assert not all(permessi_sicuri(s, IO, cartella=False) for s in contenuto)
