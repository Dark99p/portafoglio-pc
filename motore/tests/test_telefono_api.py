"""API del telefono (fase A8): abbina, stato, cartella, copia dopo ogni modifica, modifiche del telefono, scollega."""

import json
from pathlib import Path

import pytest
from aiuti import cliente

from portafoglio import telefono
from portafoglio.database import apri_database
from portafoglio.sviluppo import crea_database_di_sviluppo
from portafoglio.web import crea_app


@pytest.fixture
def ambiente(tmp_path):
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    cartella = tmp_path / "Portafoglio-telefono"
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella_telefono=cartella)
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"}), cartella


def copia(cartella, chiave):
    return telefono.apri(chiave, json.loads((cartella / telefono.FILE_PC).read_text(encoding="utf-8")), "dal-pc")


def test_abbinare_mostra_codice_e_qr_e_scrive_subito_la_copia(ambiente):
    client, cartella = ambiente
    assert client.get("/api/telefono").json() == {"abbinato": False, "cartella": str(cartella), "ultima_copia": None, "esito": None}
    risposta = client.post("/api/telefono/abbina").json()
    assert risposta["codice"].startswith("PF1-") and risposta["qr"].startswith('<svg xmlns="http://www.w3.org/2000/svg"')  # senza xmlns l'<img> non lo disegna
    chiave = telefono.chiave_da_codice(risposta["codice"])
    assert copia(cartella, chiave)["dati"]["conti"]
    stato = client.get("/api/telefono").json()
    assert stato["abbinato"] is True and stato["ultima_copia"]


def test_dopo_una_modifica_sul_pc_la_copia_si_aggiorna(ambiente):
    client, cartella = ambiente
    chiave = telefono.chiave_da_codice(client.post("/api/telefono/abbina").json()["codice"])
    impronta = client.get("/api/movimenti", params={"mese": "2026-10"}).json()[0]["impronta"]
    assert client.patch(f"/api/movimenti/{impronta}", json={"categoria": "Altro", "crea_regola": False}).status_code == 200
    movimento = next(m for m in copia(cartella, chiave)["dati"]["movimenti"] if m["impronta"] == impronta)
    assert movimento["categoria"] == "Altro"


def test_le_modifiche_del_telefono_si_applicano_e_la_copia_lo_dice(ambiente):
    client, cartella = ambiente
    chiave = telefono.chiave_da_codice(client.post("/api/telefono/abbina").json()["codice"])
    modifiche = [{"id": "t1", "quando": "2026-10-27T11:00", "tipo": "aggiungiRegola", "testo": "farmacia", "categoria": "Altro"}]
    (cartella / telefono.FILE_TELEFONO).write_text(json.dumps(telefono.chiudi(chiave, {"modifiche": modifiche}, "dal-telefono")), encoding="utf-8")
    esito = client.post("/api/telefono/sincronizza").json()
    assert esito["applicate"] == 1 and esito["errore"] == ""
    assert "t1" in copia(cartella, chiave)["applicate"]
    assert any(r["testo"] == "farmacia" for r in client.get("/api/regole").json())
    assert client.get("/api/telefono").json()["esito"]["applicate"] == 1


def test_scollegare_toglie_la_chiave_e_la_copia(ambiente):
    client, cartella = ambiente
    client.post("/api/telefono/abbina")
    assert client.delete("/api/telefono").status_code == 204
    assert client.get("/api/telefono").json()["abbinato"] is False
    assert not (cartella / telefono.FILE_PC).exists()


def test_la_cartella_si_puo_cambiare_solo_con_un_percorso_completo(ambiente, tmp_path):
    client, _ = ambiente
    assert client.put("/api/telefono/cartella", json={"cartella": "relativa"}).status_code == 422
    nuova = tmp_path / "Syncthing" / "Portafoglio-telefono"
    assert client.put("/api/telefono/cartella", json={"cartella": str(nuova)}).status_code == 200
    assert client.get("/api/telefono").json()["cartella"] == str(nuova)
    client.post("/api/telefono/abbina")
    assert (nuova / telefono.FILE_PC).is_file()


@pytest.mark.parametrize("rete", [r"\\server\condivisa\Telefono", "//server/condivisa/Telefono", r"\\?\UNC\server\c\T"])
def test_la_cartella_del_telefono_non_va_in_rete(ambiente, rete, monkeypatch):
    # i dati restano sul PC: niente cartelle di rete (e Windows non manda le credenziali a un server estraneo)
    client, _ = ambiente
    tentativi = []
    monkeypatch.setattr(Path, "mkdir", lambda self, *a, **k: tentativi.append(self))
    risposta = client.put("/api/telefono/cartella", json={"cartella": rete})
    assert risposta.status_code == 422 and "rete" in risposta.json()["detail"]
    assert tentativi == []  # nemmeno un tentativo di raggiungere il server


def test_le_api_del_telefono_vogliono_l_intestazione(ambiente):
    client, _ = ambiente
    assert client.post("/api/telefono/abbina", headers={"X-Portafoglio": ""}).status_code == 403


def test_syncthing_dispositivi_e_condivisione_della_cartella(tmp_path):
    """Fase A9: dalla scheda Telefono si sceglie con chi condividere la cartella; la crea Portafoglio in Syncthing."""
    from test_syncthing import SyncthingFinto

    from portafoglio import syncthing

    finto = SyncthingFinto()
    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    cartella = tmp_path / "Telefono"
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella_telefono=cartella, syncthing=lambda: syncthing.Syncthing(finto))
    client = cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    stato = client.get("/api/telefono/syncthing").json()
    assert stato == {"disponibile": True, "errore": "", "dispositivi": [{"id": "TELEFON-BBBB", "nome": "Telefono SM-S928B"}, {"id": "TABLETT-CCCC", "nome": "Tablet"}], "condivisa_con": None}
    assert client.post("/api/telefono/syncthing", json={"dispositivi": ["TELEFON-BBBB"]}).json()["condivisa_con"] == ["TELEFON-BBBB"]
    assert finto.cartelle[syncthing.ID_CARTELLA]["path"] == str(cartella)
    assert client.post("/api/telefono/syncthing", json={"dispositivi": ["SCONOSC-DDDD"]}).status_code == 422


def test_syncthing_spento_lo_dice_senza_rompere_niente(tmp_path):
    from portafoglio import syncthing

    def spento():
        raise syncthing.NonDisponibile("Syncthing non risponde: è acceso su questo PC?")

    crea_database_di_sviluppo(tmp_path / "s.db", "k")
    app = crea_app(lambda: apri_database(tmp_path / "s.db", "k"), cartella_telefono=tmp_path / "T", syncthing=spento)
    client = cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})
    assert client.get("/api/telefono/syncthing").json() == {"disponibile": False, "errore": "Syncthing non risponde: è acceso su questo PC?", "dispositivi": [], "condivisa_con": None}
    assert client.post("/api/telefono/syncthing", json={"dispositivi": []}).status_code == 503
