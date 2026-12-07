import pytest
from aiuti import cliente

from portafoglio import cassaforte
from portafoglio.web import crea_app

BUONA = "Casa#2026xyz"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)
    monkeypatch.setattr(cassaforte, "PARAMETRI_ARGON2", {"time_cost": 1, "memory_cost": 8, "parallelism": 1})
    monkeypatch.setenv("PORTAFOGLIO_BACKUP", str(tmp_path / "Backup"))
    app = crea_app(cartella=tmp_path / "dati", cartella_report=tmp_path / "Report")
    return cliente(app, base_url="http://127.0.0.1", headers={"X-Portafoglio": "1"})


def test_backup_automatico_allo_sblocco_e_a_mano(client, tmp_path):
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    stato = client.get("/api/backup").json()
    assert stato["cartella"] == str(tmp_path / "Backup") and len(stato["backup"]) == 1  # il primo, subito
    client.post("/api/sicurezza/blocca")
    client.post("/api/sicurezza/sblocca", json={"password": BUONA})
    assert len(client.get("/api/backup").json()["backup"]) == 1  # meno di 6 giorni: non ne fa un altro
    fatto = client.post("/api/backup").json()
    assert fatto["nome"].startswith("Portafoglio ") and fatto["nome"].endswith(".backup")


def test_ripristino_della_stessa_installazione_tiene_la_password_attuale(client, tmp_path):
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    nome = client.get("/api/backup").json()["backup"][0]["nome"]
    client.post("/api/sicurezza/cambia", json={"vecchia": BUONA, "nuova": "Nuova#Password9"})
    risposta = client.post("/api/backup/ripristina", json={"nome": nome})
    assert risposta.status_code == 200 and "prima del ripristino" in risposta.json()["prima"]
    assert risposta.json()["chiavi"] == "attuali" and client.get("/api/conti").status_code == 200
    client.post("/api/sicurezza/blocca")
    assert client.post("/api/sicurezza/sblocca", json={"password": BUONA}).status_code == 401  # la vecchia non torna
    assert client.post("/api/sicurezza/sblocca", json={"password": "Nuova#Password9"}).status_code == 200


@pytest.mark.parametrize("nome", ["../dati/chiavi.json", "C:\\Windows\\win.ini", "inesistente.backup", "Portafoglio x.backup"])
def test_ripristino_solo_dai_backup_dell_elenco(client, nome):
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    assert client.post("/api/backup/ripristina", json={"nome": nome}).status_code == 404


def test_disco_dei_backup_non_raggiungibile(client, monkeypatch):
    monkeypatch.setenv("PORTAFOGLIO_BACKUP", "Q:\\non\\esiste")
    client.post("/api/sicurezza/crea", json={"password": BUONA})  # lo sblocco riesce comunque
    assert client.get("/api/conti").status_code == 200
    risposta = client.post("/api/backup")
    assert risposta.status_code == 503 and "non è raggiungibile" in risposta.json()["detail"]


def test_csrf_sui_backup(tmp_path, monkeypatch):
    monkeypatch.delenv("PORTAFOGLIO_CHIAVE", raising=False)
    grezzo = cliente(crea_app(cartella=tmp_path / "dati"), base_url="http://127.0.0.1")
    assert grezzo.post("/api/backup").status_code == 403
    assert grezzo.post("/api/backup/ripristina", json={"nome": "x"}).status_code == 403


def test_il_ripristino_non_riporta_in_vita_la_chiave_del_telefono(client, tmp_path):
    """Revisione di sicurezza A8: un backup fatto quando il telefono era abbinato non deve ridare valore a quella chiave."""
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    client.post("/api/telefono/abbina")
    nome = client.post("/api/backup").json()["nome"]
    client.delete("/api/telefono")  # telefono perso: scollegato
    assert client.post("/api/backup/ripristina", json={"nome": nome}).status_code == 200
    assert client.get("/api/telefono").json()["abbinato"] is False


def test_ripristino_con_il_database_in_uso_dice_di_riprovare(client, monkeypatch):
    # su Windows un'altra connessione aperta (il giro del telefono, le email) blocca lo scambio del file
    client.post("/api/sicurezza/crea", json={"password": BUONA})
    nome = client.get("/api/backup").json()["backup"][0]["nome"]
    from portafoglio import scrittura

    def in_uso(a, b):
        raise PermissionError(32, "Il file è in uso da un altro processo")

    monkeypatch.setattr(scrittura.os, "replace", in_uso)
    risposta = client.post("/api/backup/ripristina", json={"nome": nome})
    assert risposta.status_code == 409 and "riprova" in risposta.json()["detail"]
