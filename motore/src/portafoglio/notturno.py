"""Aggiornamento del lunedì, lanciato dall'Operazione pianificata di Windows: python -m portafoglio.notturno

- Senza password (protezione di Windows) o in sviluppo: apre il database, scarica, crea i report PDF.
- Con la password: il database non si può aprire senza Leonardo. Scarica i movimenti e li chiude nella cassetta
  (cartella "posta") con la chiave pubblica; allo sblocco l'app li importa e crea i report delle settimane mancanti.
Nel registro (notturno.log) e nelle notifiche non finiscono mai importi, descrizioni o nomi delle banche.
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlcipher3 import dbapi2 as sqlcipher

from portafoglio import cassaforte
from portafoglio.backup import ErroreBackup, cartella_backup, crea_backup, serve_un_backup
from portafoglio.cartelle import POWERSHELL, cartella_dati, programma_di_windows
from portafoglio.cartelle import cartella_report as _cartella_report
from portafoglio.cassetta import CassettaNonValida, apri, chiudi, genera_coppia
from portafoglio.collegamento import Banca, aggiorna, data_inizio, scarica
from portafoglio.database import apri_database
from portafoglio.enable_banking import ClienteEB, ErroreBanca, app_id, percorso_chiave
from portafoglio.pdf import crea_report_mancanti
from portafoglio.posta_ordini import leggi_tutte
from portafoglio.scrittura import scrivi_atomico

Notifica = Callable[[str, str], None]
_CHIAVE_PRIVATA = "cassetta_privata"


def registra(conn: sqlcipher.Connection, inizio: str, esito: str, nuovi: int, messaggio: str = "") -> None:
    with conn:
        conn.execute(
            "INSERT INTO aggiornamenti (inizio, fine, esito, nuovi, messaggio) VALUES (?, ?, ?, ?, ?)",
            (inizio, datetime.now().isoformat(timespec="seconds"), esito, nuovi, messaggio),
        )


def prepara_notte(conn: sqlcipher.Connection, cartella: Path) -> None:
    """Dopo ogni sblocco: chiave pubblica della cassetta e elenco dei conti da leggere (solo uid e ultima data)."""
    riga = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (_CHIAVE_PRIVATA,)).fetchone()
    file_pubblica = cartella / "cassetta.pub"
    if not riga or not file_pubblica.is_file():
        privata, pubblica = genera_coppia()
        with conn:
            conn.execute("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES (?, ?)", (_CHIAVE_PRIVATA, privata))
        scrivi_atomico(file_pubblica, pubblica)
    conti = [
        {"uid": uid, "ultimo": ultimo}
        for uid, ultimo in conn.execute(
            "SELECT b.uid, (SELECT max(data) FROM movimenti m WHERE m.conto = b.conto AND m.origine = 'banca')"
            " FROM conti_banca b WHERE b.sessione IS NOT NULL"
        )
    ]
    scrivi_atomico(cartella / "collegamenti.json", json.dumps({"conti": conti}).encode())


class _BancaDaCassetta:
    """Fa da banca all'aggiornamento usando i dati scaricati di notte."""

    def __init__(self, contenuto: dict[str, Any]) -> None:
        self.conti = {c["uid"]: c for c in contenuto.get("conti", [])}

    def saldo(self, uid: str) -> int | None:
        return self.conti.get(uid, {}).get("saldo")

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        return self.conti.get(uid, {}).get("movimenti", [])


def svuota_cassetta(conn: sqlcipher.Connection, cartella: Path, oggi: date, cartella_report: Path) -> dict[str, int]:
    """Allo sblocco: importa le buste della notte (in ordine), crea i report mancanti, prepara la notte dopo."""
    totale = {"buste": 0, "nuovi": 0}
    riga = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (_CHIAVE_PRIVATA,)).fetchone()
    for busta in sorted((cartella / "posta").glob("*.bin")) if riga else []:
        try:
            contenuto = json.loads(apri(busta.read_bytes(), bytes(riga[0])))
            creato = str(contenuto["creato"])
            date.fromisoformat(creato[:10])
        except (CassettaNonValida, ValueError, KeyError, TypeError):
            busta.rename(busta.with_suffix(".rovinata"))  # tenuta da parte, non blocca le altre
            continue
        risultato = aggiorna(conn, _BancaDaCassetta(contenuto), creato)
        registra(conn, creato, "ok", risultato["nuovi"], "scaricato di notte, importato allo sblocco")
        busta.unlink()
        totale["buste"] += 1
        totale["nuovi"] += risultato["nuovi"]
    crea_report_mancanti(conn, oggi, cartella_report)
    prepara_notte(conn, cartella)
    return totale


def _scarica_in_cassetta(cartella: Path, banca: Banca, adesso: str) -> int:
    elenco = json.loads((cartella / "collegamenti.json").read_text(encoding="utf-8"))
    pubblica = (cartella / "cassetta.pub").read_bytes()
    oggi = date.fromisoformat(adesso[:10])
    conti = []
    for c in elenco["conti"]:
        dal = data_inizio(c["ultimo"], oggi)
        conti.append({"uid": c["uid"], "movimenti": scarica(banca, c["uid"], dal, oggi, primo=not c["ultimo"]),
                      "saldo": banca.saldo(c["uid"])})
    contenuto = json.dumps({"creato": adesso, "conti": conti}).encode()
    nome = adesso.replace(":", "").replace("-", "")
    scrivi_atomico(cartella / "posta" / f"{nome}.bin", chiudi(contenuto, pubblica))
    return len(conti)


def notifica_windows(titolo: str, testo: str) -> None:
    """Notifica di Windows tramite PowerShell. I testi passano da variabili d'ambiente, mai dentro lo script."""
    script = (
        "$t=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
        "$x=$t::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$n=$x.GetElementsByTagName('text');"
        "$null=$n.Item(0).AppendChild($x.CreateTextNode($env:PF_TITOLO));"
        "$null=$n.Item(1).AppendChild($x.CreateTextNode($env:PF_TESTO));"
        "$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "$t::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    try:
        subprocess.run(
            [programma_di_windows(*POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "PF_TITOLO": titolo, "PF_TESTO": testo},
            timeout=30, check=False, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        pass  # una notifica mancata non deve far fallire l'aggiornamento


def _scrivi_log(cartella: Path, adesso: str, esito: dict[str, Any]) -> None:
    riga = f"{adesso} modo={esito.get('modo', '-')} esito={esito['esito']} conti={esito.get('conti', 0)}"
    with (cartella / "notturno.log").open("a", encoding="utf-8") as registro:
        registro.write(riga + (f" errore={esito['messaggio']}" if esito["esito"] == "errore" else "") + "\n")


def esegui(cartella: Path, banca: Banca, adesso: str, notifica: Notifica = notifica_windows,
           cartella_report: Path | None = None) -> dict[str, Any]:
    report = cartella_report or _cartella_report()
    file_chiavi = cartella / "chiavi.json"
    sviluppo = os.environ.get("PORTAFOGLIO_CHIAVE")
    esito: dict[str, Any] = {"esito": "ok", "nuovi": 0}
    conn: sqlcipher.Connection | None = None
    chiave: bytes | None = None  # solo per il database vero: il backup del database di prova non serve
    try:
        if sviluppo:
            conn = apri_database(cartella / "sviluppo.db", sviluppo)
        elif not file_chiavi.is_file() or not (cartella / "portafoglio.db").is_file():
            esito = {"esito": "saltato", "messaggio": "app non ancora configurata"}
        elif not cassaforte.stato(file_chiavi)["con_password"]:
            chiave = cassaforte.apri_senza_password(file_chiavi)
            conn = apri_database(cartella / "portafoglio.db", chiave)
        if conn is not None:
            esito["modo"] = "diretto"
            risultato = aggiorna(conn, banca, adesso)
            esito.update(conti=risultato["conti"], nuovi=risultato["nuovi"])
            registra(conn, adesso, "ok", risultato["nuovi"], "aggiornamento notturno")
            try:
                leggi_tutte(conn, date.fromisoformat(adesso[:10]))
            except Exception as errore:  # noqa: BLE001  (le email non fermano mai il report)
                registra(conn, adesso, "errore", 0, f"email: {type(errore).__name__}")
            crea_report_mancanti(conn, date.fromisoformat(adesso[:10]), report)
            prepara_notte(conn, cartella)
            momento = datetime.fromisoformat(adesso)
            if chiave and serve_un_backup(cartella_backup(), momento):
                try:
                    crea_backup(conn, chiave, cartella, cartella_backup(), momento)
                except ErroreBackup as errore:
                    registra(conn, adesso, "errore", 0, f"backup: {errore}")
            notifica("Portafoglio", "Il report del lunedì è pronto: lo trovi nell'app e in Documenti\\Portafoglio\\Report.")
        elif esito["esito"] == "ok":
            esito.update(modo="cassetta", conti=_scarica_in_cassetta(cartella, banca, adesso))
            notifica("Portafoglio", "Movimenti nuovi scaricati. Apri Portafoglio per vedere il report.")
    except (ErroreBanca, OSError, KeyError, ValueError) as errore:
        messaggio = str(errore) if isinstance(errore, ErroreBanca) else type(errore).__name__
        esito.update(esito="errore", messaggio=messaggio)
        if conn is not None:
            registra(conn, adesso, "errore", 0, messaggio)
        notifica("Portafoglio", f"Aggiornamento non riuscito: {messaggio} Apri Portafoglio: se serve, ricollega la banca.")
    finally:
        if conn is not None:
            conn.close()
    _scrivi_log(cartella, adesso, esito)
    return esito


if __name__ == "__main__":
    cartella = cartella_dati()
    risultato = esegui(cartella, ClienteEB(app_id(), percorso_chiave()), datetime.now().isoformat(timespec="seconds"))
    sys.exit(0 if risultato["esito"] != "errore" else 1)
