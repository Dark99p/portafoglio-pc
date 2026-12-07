from typing import Any

from portafoglio.collegamento import COLORI_CONTI, aggiorna, collegamenti, salva_sessione, scollega
from portafoglio.database import _SCHEMA_1, _SCHEMA_2, _SCHEMA_3, apri_database

SESSIONE = {
    "session_id": "sess-1",
    "access": {"valid_until": "2027-04-23T00:00:00+00:00"},
    "accounts": [
        {"uid": "uid-a", "account_id": {"iban": "FI0000000000001234"}, "name": "Conto prova", "currency": "EUR"},
        {"uid": "uid-b", "account_id": {"iban": "FI0000000000005678"}, "name": "", "currency": "EUR"},
    ],
}


def _mov(rif: str, giorno: str, importo: str, verso: str = "DBIT", nome: str = "Esselunga Prova") -> dict[str, Any]:
    chi = "creditor" if verso == "DBIT" else "debtor"
    return {"entry_reference": rif, "status": "BOOK", "credit_debit_indicator": verso, "booking_date": giorno,
            "transaction_amount": {"amount": importo, "currency": "EUR"}, chi: {"name": nome}}


class BancaFinta:
    def __init__(self) -> None:
        self.dati: dict[str, list[dict[str, Any]]] = {
            "uid-a": [_mov("a1", "2026-10-01", "20.00"), _mov("a2", "2026-10-03", "1000.00", "CRDT", "Ditta Finta")],
            "uid-b": [],
        }
        self.saldi = {"uid-a": 500000, "uid-b": 1000}
        self.chieste: list[tuple[str, str, str]] = []

    def saldo(self, uid: str) -> int | None:
        return self.saldi[uid]

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        self.chieste.append((uid, dal, al))
        return self.dati[uid]


def _db(tmp_path):
    return apri_database(tmp_path / "p.db", "chiave-di-prova")


def test_salva_sessione_crea_i_conti_una_volta(tmp_path):
    conn = _db(tmp_path)
    assert salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00") == ["mock-aspsp-1234", "mock-aspsp-5678"]
    assert salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:05:00") == ["mock-aspsp-1234", "mock-aspsp-5678"]
    righe = conn.execute("SELECT id, banca, nome, colore FROM conti ORDER BY rowid").fetchall()
    assert [(r[0], r[1], r[2]) for r in righe] == [("mock-aspsp-1234", "Mock ASPSP", ""), ("mock-aspsp-5678", "Mock ASPSP", "")]  # "name" è l'intestatario: non si usa
    assert righe[0][3] != righe[1][3] and {r[3] for r in righe} <= set(COLORI_CONTI)
    assert collegamenti(conn) == [{"id": "sess-1", "banca": "Mock ASPSP", "paese": "FI", "valido_fino": "2027-04-23",
                                   "conti": ["mock-aspsp-1234", "mock-aspsp-5678"]}]


def test_colore_libero_anche_se_i_conti_di_prova_ne_usano(tmp_path):
    conn = _db(tmp_path)
    with conn:
        conn.execute("INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('uc', 'UniCredit', 'x', ?, '2026-01-01')",
                     (COLORI_CONTI[0],))
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    colori = [r[0] for r in conn.execute("SELECT colore FROM conti ORDER BY rowid")]
    assert len(set(colori)) == 3


def test_aggiorna_importa_senza_doppioni_e_allinea_il_saldo(tmp_path):
    conn, banca = _db(tmp_path), BancaFinta()
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    assert aggiorna(conn, banca, "2026-10-25T10:01:00") == {"conti": 2, "nuovi": 2, "doppioni": 0,
                                                            "storico": {"mock-aspsp-1234": "2026-10-01"}}
    assert banca.chieste[0] == ("uid-a", "2026-01-01", "2026-10-25")  # primo scaricamento: dal 1° gennaio
    righe = conn.execute("SELECT data, descrizione, importo_cent, origine, categoria FROM movimenti ORDER BY data").fetchall()
    assert [r[:4] for r in righe] == [("2026-10-01", "Esselunga Prova", -2000, "banca"), ("2026-10-03", "Ditta Finta", 100000, "banca")]
    assert righe[0][4] == "Spesa alimentare"  # le regole valgono anche per la banca
    saldo = conn.execute("SELECT saldo_iniziale_cent FROM conti WHERE id = 'mock-aspsp-1234'").fetchone()[0]
    assert saldo + 100000 - 2000 == 500000

    banca.dati["uid-a"].append(_mov("a3", "2026-10-24", "5.00"))
    assert aggiorna(conn, banca, "2026-10-26T10:00:00") == {"conti": 2, "nuovi": 1, "doppioni": 2, "storico": {}}
    assert banca.chieste[2] == ("uid-a", "2026-09-28", "2026-10-26")  # dall'ultimo movimento meno 5 giorni


def test_scollega_tiene_conti_e_movimenti(tmp_path):
    conn = _db(tmp_path)
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    aggiorna(conn, BancaFinta(), "2026-10-25T10:01:00")
    scollega(conn, "sess-1")
    assert collegamenti(conn) == []
    assert conn.execute("SELECT count(*) FROM conti").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM movimenti").fetchone()[0] == 2


def test_migrazione_v3_a_v5(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'chiave-di-prova'")
    vecchio.executescript(_SCHEMA_1 + _SCHEMA_2 + _SCHEMA_3 + "PRAGMA user_version = 3;")
    vecchio.close()
    conn = _db(tmp_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    assert collegamenti(conn) == []


def _sessione(id_: str, *conti: dict[str, Any]) -> dict[str, Any]:
    return {"session_id": id_, "access": {"valid_until": "2027-04-23T00:00:00+00:00"}, "accounts": list(conti)}


PRINCIPALE = {"uid": "u1", "identification_hash": "hash-principale", "account_id": {"iban": "IT00X0000000000000000009999"},
              "cash_account_type": "CACC", "currency": "EUR"}
SALVADANAIO = {"uid": "u2", "identification_hash": "hash-salvadanaio", "account_id": {"other": {"identification": "x", "scheme_name": "OTHI"}},
               "cash_account_type": "SVGS", "currency": "EUR"}


def test_ricollegando_i_conti_non_si_duplicano(tmp_path):
    conn = _db(tmp_path)
    assert salva_sessione(conn, _sessione("s1", PRINCIPALE), "Revolut", "IT", "2026-10-26T10:00:00") == ["revolut-9999"]
    # nuovo consenso: la banca dà uid nuovi, lo stesso conto e un salvadanaio appena creato
    nuovi = salva_sessione(conn, _sessione("s2", {**PRINCIPALE, "uid": "u9"}, SALVADANAIO), "Revolut", "IT", "2026-10-27T10:00:00")
    assert nuovi[0] == "revolut-9999" and len(nuovi) == 2
    assert conn.execute("SELECT count(*) FROM conti").fetchone()[0] == 2
    assert collegamenti(conn) == [{"id": "s2", "banca": "Revolut", "paese": "IT", "valido_fino": "2027-04-23", "conti": nuovi}]
    assert conn.execute("SELECT uid FROM conti_banca WHERE conto = 'revolut-9999'").fetchone()[0] == "u9"


def test_i_sottoconti_nascono_come_risparmio(tmp_path):
    conn = _db(tmp_path)
    ids = salva_sessione(conn, _sessione("s1", PRINCIPALE, SALVADANAIO), "Revolut", "IT", "2026-10-26T10:00:00")
    risparmio = dict(conn.execute("SELECT id, risparmio FROM conti").fetchall())
    assert risparmio == {ids[0]: 0, ids[1]: 1}


def test_scollegare_e_ricollegare_ritrova_lo_stesso_conto(tmp_path):
    conn = _db(tmp_path)
    salva_sessione(conn, _sessione("s1", PRINCIPALE), "Revolut", "IT", "2026-10-26T10:00:00")
    scollega(conn, "s1")
    assert salva_sessione(conn, _sessione("s3", {**PRINCIPALE, "uid": "u7"}), "Revolut", "IT", "2026-10-28T10:00:00") == ["revolut-9999"]
    assert conn.execute("SELECT count(*) FROM conti").fetchone()[0] == 1


def test_migrazione_v4_tiene_il_conto_collegato(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    from portafoglio.database import _SCHEMA_4

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'chiave-di-prova'")
    vecchio.executescript(_SCHEMA_1 + _SCHEMA_2 + _SCHEMA_3 + _SCHEMA_4 + """
        INSERT INTO conti (id, banca, tipo, colore, data_saldo_iniziale) VALUES ('mock-1', 'Mock ASPSP', 'corrente', '#2563eb', '2026-10-26');
        INSERT INTO sessioni_banca VALUES ('s1', 'Mock ASPSP', 'FI', '2027-04-23', '2026-10-26');
        INSERT INTO conti_banca VALUES ('uid-vecchio', 'mock-1', 's1');
        PRAGMA user_version = 4;""")
    vecchio.close()
    conn = _db(tmp_path)
    assert collegamenti(conn)[0]["conti"] == ["mock-1"]
    assert conn.execute("SELECT impronta, uid, risparmio FROM conti_banca JOIN conti ON id = conto").fetchone() == ("uid:uid-vecchio", "uid-vecchio", 0)


class BancaPrudente(BancaFinta):
    """Banca che rifiuta le richieste più vecchie di 90 giorni (capita senza il cliente presente)."""

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        from datetime import date, timedelta

        from portafoglio.enable_banking import ErroreBanca

        if date.fromisoformat(dal) < date.fromisoformat(al) - timedelta(days=90):
            self.chieste.append((uid, dal, al))
            raise ErroreBanca("Enable Banking ha risposto con un errore (422).")
        return super().movimenti(uid, dal, al)


def test_se_la_banca_rifiuta_gennaio_riprova_con_90_giorni(tmp_path):
    conn, banca = _db(tmp_path), BancaPrudente()
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    assert aggiorna(conn, banca, "2026-10-25T10:01:00")["nuovi"] == 2
    assert [c[1] for c in banca.chieste[:2]] == ["2026-01-01", "2026-07-28"]


def test_dopo_mesi_spento_non_chiede_oltre_89_giorni(tmp_path):
    conn, banca = _db(tmp_path), BancaFinta()
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-01-10T10:00:00")
    banca.dati["uid-a"] = [_mov("v1", "2026-01-05", "1.00")]
    aggiorna(conn, banca, "2026-01-10T10:00:00")
    aggiorna(conn, banca, "2026-10-25T10:00:00")
    assert banca.chieste[-2][1] == "2026-07-28"


def _con_causale(rif: str, nome: str, causale: str) -> dict[str, Any]:
    return {**_mov(rif, "2026-10-11", "6.00", nome=nome), "remittance_information": [causale]}


def test_nome_e_causale_uguali_si_scrivono_una_volta(tmp_path):
    """Revolut manda spesso lo stesso testo come nome e come causale: "Bar Prova · Bar Prova" diventa "Bar Prova"."""
    conn, banca = _db(tmp_path), BancaFinta()
    banca.dati["uid-a"] = [_con_causale("", "Bar Prova Srls", "Bar Prova Srls"), _con_causale("r2", "Mario Rossi", "Cena")]
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    aggiorna(conn, banca, "2026-10-25T10:01:00")
    descrizioni = sorted(r[0] for r in conn.execute("SELECT descrizione FROM movimenti"))
    assert descrizioni == ["Bar Prova Srls", "Mario Rossi · Cena"]
    # l'impronta resta quella di prima (testo intero): riscaricando non nascono doppioni
    assert aggiorna(conn, banca, "2026-10-26T10:00:00")["nuovi"] == 0


def test_migrazione_v7_pulisce_le_descrizioni_doppie(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    from portafoglio.database import _MIGRAZIONI

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'chiave-di-prova'")
    for numero in range(1, 7):
        vecchio.executescript(_MIGRAZIONI[numero])
    vecchio.execute("PRAGMA user_version = 6")
    for impronta, descrizione, origine in [("1", "Bar Prova Srls · Bar Prova Srls", "banca"), ("2", "Mario Rossi · Cena", "banca"),
                                           ("3", "Uguale · Uguale", "file")]:
        vecchio.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il)"
                        " VALUES (?, 'c', '2026-10-01', ?, -100, ?, '2026-10-01')", (impronta, descrizione, origine))
    vecchio.commit()
    vecchio.close()
    conn = _db(tmp_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    assert [r[0] for r in conn.execute("SELECT descrizione FROM movimenti ORDER BY impronta")] == [
        "Bar Prova Srls", "Mario Rossi · Cena", "Uguale · Uguale"]  # solo i movimenti della banca


def test_migrazione_v8_anche_con_maiuscole_e_spazi_diversi(tmp_path):
    from sqlcipher3 import dbapi2 as sqlcipher

    from portafoglio.database import _MIGRAZIONI

    vecchio = sqlcipher.connect(str(tmp_path / "p.db"))
    vecchio.execute("PRAGMA key = 'chiave-di-prova'")
    for numero in range(1, 8):
        vecchio.executescript(_MIGRAZIONI[numero])
    vecchio.execute("PRAGMA user_version = 7")
    for impronta, descrizione in [("1", "Bar Prova Srls · BAR PROVA SRLS"), ("2", "Bar Prova · Bar Prova "), ("3", "Mario · Cena")]:
        vecchio.execute("INSERT INTO movimenti (impronta, conto, data, descrizione, importo_cent, origine, creato_il)"
                        " VALUES (?, 'c', '2026-10-01', ?, -100, 'banca', '2026-10-01')", (impronta, descrizione))
    vecchio.commit()
    vecchio.close()
    conn = _db(tmp_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    assert [r[0] for r in conn.execute("SELECT descrizione FROM movimenti ORDER BY impronta")] == [
        "Bar Prova Srls", "Bar Prova", "Mario · Cena"]


def test_il_saldo_si_chiede_fuori_dalla_transazione(tmp_path):
    # revisione 1/11: la richiesta del saldo (fino a 30 s di rete) non deve tenere bloccato il database in scrittura,
    # e un suo errore non deve cancellare i movimenti appena salvati
    conn = _db(tmp_path)
    salva_sessione(conn, SESSIONE, "Mock ASPSP", "FI", "2026-10-25T10:00:00")
    banca = BancaFinta()
    durante: list[bool] = []
    originale = banca.saldo

    def saldo(uid: str) -> int | None:
        durante.append(conn.in_transaction)
        return originale(uid)

    banca.saldo = saldo  # type: ignore[method-assign]
    aggiorna(conn, banca, "2026-10-25T11:00:00")
    assert durante and not any(durante)
