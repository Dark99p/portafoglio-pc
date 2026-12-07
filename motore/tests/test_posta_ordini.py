import imaplib
from datetime import date
from pathlib import Path
from typing import ClassVar

import pytest

from portafoglio.database import apri_database
from portafoglio.ordini import OrdineGrezzo
from portafoglio.posta_ordini import (
    MASSIMA_DIMENSIONE,
    ErroreEmail,
    aggiungi_casella,
    leggi_casella,
    leggi_tutte,
    server_per,
)

EMAIL = Path(__file__).parent / "file" / "email"


class ImapFinto:
    """Server IMAP finto con le email inventate di tests/file/email."""

    casi: ClassVar[dict[str, bytes]] = {}
    password_giusta = "app-password-finta"

    def __init__(self, server: str, porta: int, timeout: float = 0) -> None:
        self.server, self.porta, self.timeout = server, porta, timeout
        self.comandi: list[tuple] = []
        self.chiuso = False
        ImapFinto.ultimo = self

    def login(self, utente: str, password: str):
        if password != self.password_giusta:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b""]

    def select(self, cartella: str, readonly: bool = False):
        self.comandi.append(("select", cartella, readonly))
        return "OK", [str(len(self.casi)).encode()]

    def search(self, charset, *criteri):
        self.comandi.append(("search", *criteri))
        parola = criteri[-1].strip('"').casefold()
        trovati = [k for k, v in self.casi.items() if parola in v.split(b"\n\n")[0].decode(errors="replace").casefold()]
        return "OK", [" ".join(trovati).encode()]

    def fetch(self, numero: str, cosa: str):
        self.comandi.append(("fetch", numero, cosa))
        if cosa == "(RFC822.SIZE)":  # come un server vero: solo la dimensione, senza scaricare il messaggio
            return "OK", [f"{numero} (RFC822.SIZE {len(self.casi[numero])})".encode()]
        return "OK", [(f"{numero} (BODY[] {{1}}".encode(), self.casi[numero]), b")"]

    def logout(self):
        self.chiuso = True
        return "BYE", [b""]


@pytest.fixture(autouse=True)
def casella_finta():
    ImapFinto.casi = {
        "1": (EMAIL / "zalando.eml").read_bytes(),
        "2": (EMAIL / "amazon-senza-schema.eml").read_bytes(),
        "3": (EMAIL / "newsletter.eml").read_bytes(),
        "4": (EMAIL / "libreria-microdata.eml").read_bytes(),
    }


def test_server_proposto_dal_dominio():
    assert server_per("utente@gmail.com") == ("imap.gmail.com", 993)
    assert server_per("utente@hotmail.it") == ("outlook.office365.com", 993)
    assert server_per("utente@libero.it") == ("imapmail.libero.it", 993)
    assert server_per("utente@dominio-sconosciuto.example") is None


def test_legge_solo_le_email_d_ordine_senza_segnarle_come_lette():
    messaggi = leggi_casella("imap.esempio", 993, "u", "app-password-finta", date(2026, 1, 1), imap=ImapFinto)
    assert sorted(m["Subject"] for _, m in messaggi) == [
        "Conferma del tuo ordine n. 10101", "Il tuo ordine 408-0000000-0000000 è stato confermato", "Ricevuta del tuo acquisto",
    ]
    finto = ImapFinto.ultimo
    assert ("select", "INBOX", True) in finto.comandi  # sola lettura
    # non le segna come lette: solo la dimensione e il messaggio con PEEK
    assert all(c[2] in ("(RFC822.SIZE)", "(BODY.PEEK[])") for c in finto.comandi if c[0] == "fetch")
    assert ("search", "SINCE", "01-Jan-2026", "SUBJECT", '"ordine"') in finto.comandi
    assert finto.chiuso and finto.timeout == 30


def test_password_sbagliata_errore_leggibile_e_logout():
    with pytest.raises(ErroreEmail, match="password per le app"):
        leggi_casella("imap.esempio", 993, "u", "sbagliata", date(2026, 1, 1), imap=ImapFinto)


def test_al_massimo_200_email(monkeypatch):
    ImapFinto.casi = {str(i): (EMAIL / "zalando.eml").read_bytes() for i in range(1, 260)}
    assert len(leggi_casella("s", 993, "u", "app-password-finta", date(2026, 1, 1), imap=ImapFinto)) == 200


def test_leggi_tutte_salva_abbina_e_non_rilegge(tmp_path):
    conn = apri_database(tmp_path / "p.db", "k")
    with conn:
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('rv', 'Revolut', 'x', '#7c3aed', '2026-01-01')")
        conn.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il)"
                     " VALUES ('m1', 'rv', '2026-10-14', 'ZALANDO SE', -5999, 'banca', 'x')")
    aggiungi_casella(conn, "prova@esempio.example", "app-password-finta", "imap.esempio", 993)
    modello = []

    def finto_modello(testo: str, data_email: str, mittente: str = "") -> OrdineGrezzo | None:
        modello.append(testo)
        return OrdineGrezzo("Amazon", "2026-10-19", 914, ["Cavo USB-C 1 metro"]) if "Cavo" in testo else None

    esito = leggi_tutte(conn, date(2026, 10, 26), imap=ImapFinto, modello=finto_modello)
    assert esito == {"caselle": 1, "ordini": 3, "abbinati": 1, "errori": []}
    assert len(modello) == 1  # solo l'email senza schema va al modello
    origini = dict(conn.execute("SELECT negozio, origine FROM ordini").fetchall())
    assert origini == {"Zalando": "schema", "Libreria Prova": "schema", "Amazon": "modello"}
    assert conn.execute("SELECT ultima_lettura, esito FROM caselle_email").fetchone() == ("2026-10-26", "ok")
    assert leggi_tutte(conn, date(2026, 10, 27), imap=ImapFinto, modello=finto_modello)["ordini"] == 0
    assert len(modello) == 1  # le email già viste non tornano al modello


def test_una_casella_che_non_risponde_non_ferma_le_altre(tmp_path):
    conn = apri_database(tmp_path / "p.db", "k")
    aggiungi_casella(conn, "rotta@esempio.example", "sbagliata", "imap.esempio", 993)
    aggiungi_casella(conn, "buona@esempio.example", "app-password-finta", "imap.esempio", 993)
    esito = leggi_tutte(conn, date(2026, 10, 26), imap=ImapFinto, modello=lambda t, d, mittente="": None)
    assert esito["ordini"] == 2 and esito["errori"] == ["rotta@esempio.example: accesso non riuscito"]
    assert conn.execute("SELECT esito FROM caselle_email WHERE indirizzo LIKE 'rotta%'").fetchone()[0].startswith("errore")


def test_imap_vero_verifica_il_certificato(monkeypatch):
    import inspect
    import ssl

    from portafoglio import posta_ordini, web

    visti = {}
    monkeypatch.setattr(imaplib, "IMAP4_SSL", lambda *a, **k: visti.update(k))
    posta_ordini.imap_sicuro("imap.esempio", 993, timeout=30)
    contesto = visti["ssl_context"]
    assert contesto.verify_mode == ssl.CERT_REQUIRED and contesto.check_hostname is True
    for funzione in (posta_ordini.leggi_casella, posta_ordini.prova_casella, posta_ordini.leggi_tutte, web.crea_app):
        assert inspect.signature(funzione).parameters["imap"].default is posta_ordini.imap_sicuro, funzione


def test_un_email_enorme_non_viene_neanche_scaricata():
    """Review 26/10, punto 4: prima si chiede la dimensione, poi si scarica solo sotto il limite."""
    ImapFinto.casi["5"] = b"Subject: Conferma ordine gigante\nFrom: x@esempio.it\n\n" + b"a" * (MASSIMA_DIMENSIONE + 1)
    messaggi = leggi_casella("imap.esempio", 993, "u", "app-password-finta", date(2026, 1, 1), imap=ImapFinto)
    assert "Conferma ordine gigante" not in [m["Subject"] for _, m in messaggi]
    scaricati = [c[1] for c in ImapFinto.ultimo.comandi if c[0] == "fetch" and c[2] == "(BODY.PEEK[])"]
    assert "5" not in scaricati
    assert "1" in scaricati  # le email normali si scaricano ancora


def test_un_email_che_rompe_l_analisi_non_blocca_le_altre(tmp_path):
    # revisione 1/11: un'email ostile o malformata che fa fallire il modello (o il parser) prima fermava tutte le
    # caselle e ultima_lettura non avanzava mai: la stessa email avrebbe bloccato la lettura per sempre
    conn = apri_database(tmp_path / "p.db", "k")
    aggiungi_casella(conn, "prova@esempio.example", "app-password-finta", "imap.esempio", 993)

    def modello_che_esplode(testo: str, data_email: str, mittente: str = "") -> OrdineGrezzo | None:
        raise IndexError("intestazione malformata")

    esito = leggi_tutte(conn, date(2026, 10, 26), imap=ImapFinto, modello=modello_che_esplode)
    assert esito["caselle"] == 1 and esito["ordini"] == 2  # le due email con schema.org si salvano lo stesso
    assert conn.execute("SELECT ultima_lettura, esito FROM caselle_email").fetchone() == ("2026-10-26", "ok")
