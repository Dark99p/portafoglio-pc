"""Il telefono (app Android, fase A8): abbinamento, copia cifrata per il telefono, modifiche del telefono applicate una volta.

Solo dati di prova e cartelle temporanee: niente Syncthing, niente rete.
"""

import json
from datetime import date, datetime

import pytest

from portafoglio import telefono
from portafoglio.casi_uso import categorie, regole_utente
from portafoglio.casi_uso.errori import Conflitto
from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo

OGGI = date(2026, 10, 27)
ADESSO = datetime(2026, 10, 27, 10, 42)


@pytest.fixture
def conn(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    return apri_database(tmp_path / "s.db", "k")


@pytest.fixture
def abbinato(conn, tmp_path):
    codice = telefono.abbina(conn)
    cartella = tmp_path / "Portafoglio-telefono"
    cartella.mkdir()
    return conn, telefono.chiave_da_codice(codice), cartella


def scrivi_dal_telefono(cartella, chiave, modifiche):
    (cartella / telefono.FILE_TELEFONO).write_text(json.dumps(telefono.chiudi(chiave, {"modifiche": modifiche}, "dal-telefono")), encoding="utf-8")


def modifica(numero, tipo, quando="2026-10-27T11:00", **campi):
    return {"id": f"m{numero}", "quando": quando, "tipo": tipo, **campi}


# --- codice di abbinamento ---

def test_il_codice_porta_la_chiave_e_riconosce_gli_errori_di_battitura():
    chiave = bytes(range(32))
    codice = telefono.codice_abbinamento(chiave)
    assert codice.startswith("PF1-") and len(codice.replace("-", "")) == 3 + 56
    assert telefono.chiave_da_codice(codice) == chiave
    assert telefono.chiave_da_codice(" " + codice.lower().replace("-", " ") + " ") == chiave  # scritto a mano
    sbagliato = codice[:-1] + ("A" if codice[-1] != "A" else "B")
    with pytest.raises(telefono.CodiceSbagliato):
        telefono.chiave_da_codice(sbagliato)
    with pytest.raises(telefono.CodiceSbagliato):
        telefono.chiave_da_codice("PF1-ABCD")


def test_abbinare_crea_una_chiave_nuova_e_scollegare_la_toglie(conn):
    assert telefono.chiave(conn) is None
    prima = telefono.chiave_da_codice(telefono.abbina(conn))
    assert telefono.chiave(conn) == prima
    seconda = telefono.chiave_da_codice(telefono.abbina(conn))
    assert seconda != prima and telefono.chiave(conn) == seconda
    telefono.scollega(conn)
    assert telefono.chiave(conn) is None


# --- copia per il telefono ---

def test_la_copia_si_apre_con_la_chiave_ed_e_nel_formato_del_telefono(abbinato):
    conn, chiave, cartella = abbinato
    assert telefono.scrivi_copia(conn, cartella, OGGI, ADESSO) is not None
    contenuto = json.loads((cartella / telefono.FILE_PC).read_text(encoding="utf-8"))
    assert set(contenuto) == {"versione", "nonce", "cifrato"}
    copia = telefono.apri(chiave, contenuto, "dal-pc")
    assert copia["oggi"] == "2026-10-27" and copia["copiaDelPc"] == "2026-10-27T10:42"
    assert set(copia) >= {"dati", "bancheAggiornate", "report", "copieDiSicurezza", "email", "applicate"}
    conto = copia["dati"]["conti"][0]
    assert set(conto) >= {"id", "banca", "nome", "tipo", "colore", "saldoIniziale", "risparmio", "collegato"}
    movimento = copia["dati"]["movimenti"][0]
    assert set(movimento) == {"impronta", "conto", "data", "descrizione", "nota", "importo", "categoria", "categoriaManuale"}
    assert isinstance(movimento["importo"], int)
    date_movimenti = [m["data"] for m in copia["dati"]["movimenti"]]
    assert date_movimenti == sorted(date_movimenti, reverse=True)  # dal più recente, come sul telefono
    assert {"nome": "Altro", "colore": "#a8a49c", "predefinita": True} in copia["dati"]["categorie"]
    with pytest.raises(telefono.FileNonValido):
        telefono.apri(bytes(32), contenuto, "dal-pc")  # un'altra chiave non apre
    with pytest.raises(telefono.FileNonValido):
        telefono.apri(chiave, contenuto, "dal-telefono")  # un altro tipo di file nemmeno


def test_senza_telefono_abbinato_non_si_scrive_niente(conn, tmp_path):
    assert telefono.scrivi_copia(conn, tmp_path, OGGI, ADESSO) is None
    assert not (tmp_path / telefono.FILE_PC).exists()


# --- modifiche dal telefono ---

def test_ogni_tipo_di_modifica_si_applica_una_volta_sola(abbinato):
    conn, chiave, cartella = abbinato
    impronta = conn.execute("SELECT impronta FROM movimenti WHERE categoria_manuale = 0 LIMIT 1").fetchone()[0]
    conto = conn.execute("SELECT id FROM conti LIMIT 1").fetchone()[0]
    modifiche = [
        modifica(1, "categoriaMovimento", impronta=impronta, categoria="Altro", creaRegola=False),
        modifica(2, "creaCategoria", nome="Palestra", colore="#be185d", parole=["mcfit"]),
        modifica(3, "aggiungiRegola", testo="farmacia", categoria="Palestra"),
        modifica(4, "modificaCategoria", nome="Palestra", nuovoNome="Sport", colore="#65a30d"),
        modifica(5, "eliminaRegola", testo="farmacia", categoria="Sport"),
        modifica(6, "conto", conto=conto, nome="Conto di prova", colore="#475569", risparmio=False),
        modifica(7, "aggiornamento"),
        modifica(8, "leggiEmail"),
    ]
    scrivi_dal_telefono(cartella, chiave, modifiche)
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 8 and esito["saltate"] == [] and esito["richieste"] == {"aggiornamento", "leggiEmail"}
    assert conn.execute("SELECT categoria, categoria_manuale FROM movimenti WHERE impronta = ?", (impronta,)).fetchone() == ("Altro", 1)
    assert conn.execute("SELECT colore FROM categorie WHERE nome = 'Sport'").fetchone() == ("#65a30d",)
    assert not conn.execute("SELECT 1 FROM categorie WHERE nome = 'Palestra'").fetchone()
    assert [r["testo"] for r in regole_utente.elenco_regole(conn) if r["categoria"] == "Sport"] == ["mcfit"]
    assert conn.execute("SELECT nome, colore FROM conti WHERE id = ?", (conto,)).fetchone() == ("Conto di prova", "#475569")
    # la stessa cartella riletta (Syncthing la ricopia, o il telefono non ha ancora visto la copia nuova)
    di_nuovo = telefono.applica_modifiche(conn, cartella)
    assert di_nuovo["applicate"] == 0 and di_nuovo["richieste"] == set()
    telefono.scrivi_copia(conn, cartella, OGGI, ADESSO)
    copia = telefono.apri(chiave, json.loads((cartella / telefono.FILE_PC).read_text(encoding="utf-8")), "dal-pc")
    assert {f"m{n}" for n in range(1, 9)} <= set(copia["applicate"])


def test_le_modifiche_vanno_in_ordine_di_tempo_e_vince_la_piu_recente(abbinato):
    conn, chiave, cartella = abbinato
    impronta = conn.execute("SELECT impronta FROM movimenti LIMIT 1").fetchone()[0]
    scrivi_dal_telefono(cartella, chiave, [
        modifica(2, "categoriaMovimento", quando="2026-10-27T12:00", impronta=impronta, categoria="Trasporti", creaRegola=False),
        modifica(1, "categoriaMovimento", quando="2026-10-27T11:00", impronta=impronta, categoria="Altro", creaRegola=False),
    ])
    telefono.applica_modifiche(conn, cartella)
    assert conn.execute("SELECT categoria FROM movimenti WHERE impronta = ?", (impronta,)).fetchone() == ("Trasporti",)


def test_una_modifica_non_piu_valida_si_salta_e_non_torna(abbinato):
    conn, chiave, cartella = abbinato
    scrivi_dal_telefono(cartella, chiave, [
        modifica(1, "aggiungiRegola", testo="farmacia", categoria="Categoria che non c'è più"),
        modifica(2, "eliminaCategoria", nome="Altro"),  # le categorie di partenza non si eliminano
        modifica(3, "tipo sconosciuto"),
        {"id": "m4", "quando": "2026-10-27T11:00", "tipo": "aggiungiRegola", "testo": 12, "categoria": None},  # campi sbagliati
        modifica(5, "aggiungiRegola", testo="farmacia", categoria="Altro"),
    ])
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 1
    assert [s["id"] for s in esito["saltate"]] == ["m1", "m2", "m3", "m4"]
    assert telefono.applica_modifiche(conn, cartella)["saltate"] == []  # già contate: non tornano


@pytest.mark.parametrize("contenuto", ["", "{non è json", '{"versione": 1, "nonce": "AAAA", "cifrato": "BBBB"}', '[1, 2, 3]'])
def test_un_file_rovinato_o_a_meta_non_rompe_niente(abbinato, contenuto):
    conn, _, cartella = abbinato
    (cartella / telefono.FILE_TELEFONO).write_text(contenuto, encoding="utf-8")
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 0 and esito["errore"]


def test_un_file_chiuso_con_la_chiave_vecchia_viene_ignorato(abbinato):
    conn, chiave_vecchia, cartella = abbinato
    telefono.abbina(conn)  # riabbinato: chiave nuova
    scrivi_dal_telefono(cartella, chiave_vecchia, [modifica(1, "aggiungiRegola", testo="farmacia", categoria="Altro")])
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 0 and "riabbina" in esito["errore"]


def test_senza_file_del_telefono_non_succede_niente(abbinato):
    conn, _, cartella = abbinato
    assert telefono.applica_modifiche(conn, cartella) == {"applicate": 0, "saltate": [], "richieste": set(), "errore": ""}


def test_un_file_troppo_grande_viene_rifiutato(abbinato):
    conn, _, cartella = abbinato
    (cartella / telefono.FILE_TELEFONO).write_bytes(b" " * (telefono.MASSIMO_FILE + 1))
    assert "troppo grande" in telefono.applica_modifiche(conn, cartella)["errore"]


# --- rinomina delle categorie (serve al telefono) ---

def test_rinominare_una_categoria_aggiorna_movimenti_e_regole(conn):
    categorie.crea_categoria(conn, "Palestra", "#be185d", ["mcfit"])
    conn.execute("UPDATE movimenti SET categoria = 'Palestra' WHERE rowid = (SELECT min(rowid) FROM movimenti)")
    categorie.rinomina_categoria(conn, "Palestra", "  Sport  e salute ")
    assert conn.execute("SELECT count(*) FROM movimenti WHERE categoria = 'Palestra'").fetchone() == (0,)
    assert conn.execute("SELECT count(*) FROM movimenti WHERE categoria = 'Sport e salute'").fetchone() == (1,)
    assert [r["categoria"] for r in regole_utente.elenco_regole(conn) if r["testo"] == "mcfit"] == ["Sport e salute"]
    with pytest.raises(Conflitto):
        categorie.rinomina_categoria(conn, "Altro", "Varie")  # di partenza
    with pytest.raises(Conflitto):
        categorie.rinomina_categoria(conn, "Sport e salute", "trasporti")  # esiste già


def test_le_modifiche_del_telefono_rispettano_gli_stessi_limiti_delle_api(abbinato):
    """Revisione di sicurezza A8: dal telefono non passa niente che le API del PC rifiuterebbero."""
    conn, chiave, cartella = abbinato
    conto = conn.execute("SELECT id FROM conti LIMIT 1").fetchone()[0]
    scrivi_dal_telefono(cartella, chiave, [
        modifica(1, "creaCategoria", nome="x" * 41, colore="#be185d", parole=[]),
        modifica(2, "creaCategoria", nome="Palestra", colore="rosso", parole=[]),
        modifica(3, "creaCategoria", nome="Palestra", colore="#be185d", parole=["p"] * 51),
        modifica(4, "creaCategoria", nome="Palestra", colore="#be185d", parole=["x" * 81]),
        modifica(5, "aggiungiRegola", testo="x" * 81, categoria="Altro"),
        modifica(6, "conto", conto=conto, nome="x" * 41, colore="#475569", risparmio=False),
        modifica(7, "conto", conto=conto, nome="Conto", colore="url(javascript:1)", risparmio=False),
        modifica(8, "modificaCategoria", nome="Altro", nuovoNome="Altro", colore="nero"),
        modifica(9, "creaCategoria", nome="   ", colore="#be185d", parole=[]),
    ])
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 0 and len(esito["saltate"]) == 9
    assert not conn.execute("SELECT 1 FROM categorie WHERE nome LIKE 'Palestra%' OR length(nome) > 40").fetchone()


@pytest.mark.parametrize("tipo", [["lista"], {"oggetto": 1}, 12])
def test_una_modifica_strana_non_blocca_le_altre(abbinato, tipo):
    """Revisione di sicurezza A8: un tipo non testuale o un errore del database diventa una modifica saltata."""
    conn, chiave, cartella = abbinato
    scrivi_dal_telefono(cartella, chiave, [
        {"id": "strana", "quando": "2026-10-27T10:00", "tipo": tipo},
        modifica(2, "aggiungiRegola", testo="farmacia", categoria="Altro"),
    ])
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 1 and [s["id"] for s in esito["saltate"]] == ["strana"]


def test_un_errore_inatteso_del_database_salta_la_modifica(abbinato, monkeypatch):
    conn, chiave, cartella = abbinato
    from portafoglio.casi_uso import regole_utente as modulo

    def guasto(*_):
        raise RuntimeError("guasto finto")

    monkeypatch.setattr(modulo, "aggiungi_regola", guasto)
    scrivi_dal_telefono(cartella, chiave, [modifica(1, "aggiungiRegola", testo="farmacia", categoria="Altro"),
                                          modifica(2, "eliminaRegola", testo="farmacia", categoria="Altro")])
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 1 and esito["saltate"][0]["id"] == "m1"


def test_ogni_copia_ha_un_numero_che_sale_sempre(abbinato, monkeypatch):
    """Revisione di sicurezza A8: il telefono rifiuta una copia vecchia rimessa nella cartella (numero più basso)."""
    conn, chiave, cartella = abbinato

    def numero():
        telefono.scrivi_copia(conn, cartella, OGGI, ADESSO)
        return telefono.apri(chiave, json.loads((cartella / telefono.FILE_PC).read_text(encoding="utf-8")), "dal-pc")["numero"]

    primo = numero()
    assert numero() > primo
    monkeypatch.setattr(telefono.time, "time", lambda: 1_000.0)  # orologio del PC tornato molto indietro
    assert numero() > primo  # il numero sale comunque


def test_ogni_dispositivo_ha_il_suo_file_e_il_pc_li_legge_tutti(abbinato):
    """Fase A9: telefono e tablet scrivono ognuno il proprio file (un solo autore per file, niente conflitti di Syncthing)."""
    conn, chiave, cartella = abbinato
    for nome, testo in (("s24", "farmacia"), ("pad7", "edicola")):
        (cartella / telefono.file_telefono(nome)).write_text(
            json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica(nome, "aggiungiRegola", testo=testo, categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 2
    assert {r["testo"] for r in regole_utente.elenco_regole(conn)} >= {"farmacia", "edicola"}
    assert telefono.applica_modifiche(conn, cartella)["applicate"] == 0


@pytest.mark.parametrize("nome", ["", "../x", "A B", "x" * 33, "pc/x"])
def test_nomi_di_dispositivo_non_validi(nome):
    with pytest.raises(ValueError):
        telefono.file_telefono(nome)


def test_un_file_rovinato_di_un_dispositivo_non_ferma_quello_dell_altro(abbinato):
    conn, chiave, cartella = abbinato
    (cartella / telefono.file_telefono("rotto")).write_text("{a metà", encoding="utf-8")
    (cartella / telefono.file_telefono("buono")).write_text(
        json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica(1, "aggiungiRegola", testo="farmacia", categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 1 and "rovinato" in esito["errore"]


def test_al_massimo_16_dispositivi_e_un_tetto_ai_byte_in_tutto(abbinato, monkeypatch):
    """Revisione di sicurezza A9: troppi file (o troppo grandi in tutto) nella cartella non bloccano il PC."""
    conn, chiave, cartella = abbinato
    for n in range(telefono.MASSIMO_DISPOSITIVI + 3):
        (cartella / telefono.file_telefono(f"d{n:02d}")).write_text(
            json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica(f"d{n}", "aggiungiRegola", testo=f"parola{n}", categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == telefono.MASSIMO_DISPOSITIVI and "troppi" in esito["errore"]
    monkeypatch.setattr(telefono, "MASSIMO_TOTALE", 1)
    assert "troppo grandi" in telefono.applica_modifiche(conn, cartella)["errore"]


def test_i_file_finti_non_consumano_il_tetto_dei_dispositivi(abbinato):
    """Revisione di sicurezza A9: file che non si aprono con la chiave non tolgono il posto ai dispositivi veri."""
    conn, chiave, cartella = abbinato
    for n in range(telefono.MASSIMO_DISPOSITIVI + 5):
        (cartella / telefono.file_telefono(f"a{n:02d}")).write_text("{finto}", encoding="utf-8")
    (cartella / telefono.file_telefono("zvero")).write_text(
        json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica("v", "aggiungiRegola", testo="farmacia", categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    assert telefono.applica_modifiche(conn, cartella)["applicate"] == 1


def test_i_dispositivi_gia_riconosciuti_si_leggono_prima_dei_file_nuovi(abbinato):
    """Revisione di sicurezza A9: la data dei file si può falsificare; prima i dispositivi che si sono già aperti."""
    import os
    conn, chiave, cartella = abbinato
    vero = cartella / telefono.file_telefono("s24")
    vero.write_text(json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica(1, "aggiungiRegola", testo="farmacia", categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    assert telefono.applica_modifiche(conn, cartella)["applicate"] == 1  # da qui «s24» è conosciuto
    for n in range(telefono.MASSIMO_DISPOSITIVI * 5):
        finto = cartella / telefono.file_telefono(f"f{n:03d}")
        finto.write_text("{finto}", encoding="utf-8")
        os.utime(finto, (4_000_000_000, 4_000_000_000))  # «nel futuro»: verrebbero prima
    vero.write_text(json.dumps(telefono.chiudi(chiave, {"modifiche": [modifica(2, "aggiungiRegola", testo="edicola", categoria="Altro")]}, "dal-telefono")), encoding="utf-8")
    esito = telefono.applica_modifiche(conn, cartella)
    assert esito["applicate"] == 1 and "troppi" in esito["errore"]


def test_il_tetto_dei_byte_conta_anche_i_file_che_non_si_aprono(abbinato, monkeypatch):
    """Revisione di sicurezza A9: anche i byte letti dai file finti consumano il tetto (niente letture senza fine)."""
    conn, _, cartella = abbinato
    monkeypatch.setattr(telefono, "MASSIMO_TOTALE", 30)
    letti = []
    vero_leggi = telefono._leggi_modifiche
    monkeypatch.setattr(telefono, "_leggi_modifiche", lambda k, f: letti.append(f.name) or vero_leggi(k, f))
    for n in range(5):
        (cartella / telefono.file_telefono(f"f{n}")).write_text("x" * 20, encoding="utf-8")
    telefono.applica_modifiche(conn, cartella)
    assert len(letti) == 1  # 20 byte letti; il secondo ne porterebbe 40, oltre il tetto di 30
