"""Syncthing sul PC (fase A9): Portafoglio crea e condivide la cartella del telefono. Syncthing finto: niente chiamate vere."""

import ctypes
import json
import sys

import pytest

from portafoglio import syncthing

CONFIG = """<configuration version="37">
    <device id="PCPCPCP-AAAA" name="PC-Leonardo"></device>
    <device id="TELEFON-BBBB" name="Telefono SM-S928B"></device>
    <device id="TABLETT-CCCC" name="Tablet"></device>
    <gui enabled="true" tls="false"><address>127.0.0.1:8384</address><apikey>chiave-di-prova</apikey></gui>
</configuration>"""


class SyncthingFinto:
    def __init__(self):
        self.cartelle: dict[str, dict] = {}
        self.chiamate: list[tuple[str, str]] = []

    def __call__(self, metodo, percorso, corpo=None):
        self.chiamate.append((metodo, percorso))
        if percorso == "/rest/system/status":
            return {"myID": "PCPCPCP-AAAA"}
        if percorso == "/rest/config/devices":
            return [{"deviceID": "PCPCPCP-AAAA", "name": "PC-Leonardo"}, {"deviceID": "TELEFON-BBBB", "name": "Telefono SM-S928B"},
                    {"deviceID": "TABLETT-CCCC", "name": "Tablet"}]
        if percorso == "/rest/config/defaults/folder":
            return {"id": "", "label": "", "path": "", "type": "sendreceive", "devices": [], "rescanIntervalS": 3600, "fsWatcherEnabled": True}
        if percorso.startswith("/rest/config/folders/"):
            nome = percorso.rsplit("/", 1)[1]
            if metodo == "GET":
                if nome not in self.cartelle:
                    raise syncthing.NonTrovata
                return self.cartelle[nome]
            self.cartelle[nome] = json.loads(json.dumps(corpo))
            return None
        raise AssertionError(percorso)


def test_legge_indirizzo_e_chiave_dal_config(tmp_path):
    (tmp_path / "config.xml").write_text(CONFIG, encoding="utf-8")
    assert syncthing.leggi_accesso(tmp_path / "config.xml") == ("http://127.0.0.1:8384", "chiave-di-prova")


@pytest.mark.parametrize("indirizzo", ["192.168.1.10:8384", "0.0.0.0:8384", "esempio.it:8384"])
def test_la_chiave_non_va_mai_fuori_da_questo_pc(tmp_path, indirizzo):
    (tmp_path / "config.xml").write_text(CONFIG.replace("127.0.0.1:8384", indirizzo), encoding="utf-8")
    with pytest.raises(syncthing.NonDisponibile):
        syncthing.leggi_accesso(tmp_path / "config.xml")


def test_senza_config_o_con_un_config_rovinato(tmp_path):
    with pytest.raises(syncthing.NonDisponibile):
        syncthing.leggi_accesso(tmp_path / "manca.xml")
    (tmp_path / "rotto.xml").write_text("<configuration><gui>", encoding="utf-8")
    with pytest.raises(syncthing.NonDisponibile):
        syncthing.leggi_accesso(tmp_path / "rotto.xml")


def test_elenca_i_dispositivi_tranne_questo_pc():
    s = syncthing.Syncthing(SyncthingFinto())
    assert s.dispositivi() == [{"id": "TELEFON-BBBB", "nome": "Telefono SM-S928B"}, {"id": "TABLETT-CCCC", "nome": "Tablet"}]


def test_crea_la_cartella_condivisa_con_i_dispositivi_scelti(tmp_path):
    finto = SyncthingFinto()
    s = syncthing.Syncthing(finto)
    assert s.condivisa_con() is None
    s.condividi(tmp_path / "Telefono", ["TELEFON-BBBB"])
    cartella = finto.cartelle[syncthing.ID_CARTELLA]
    assert cartella["label"] == "Portafoglio-telefono" and cartella["path"] == str(tmp_path / "Telefono") and cartella["type"] == "sendreceive"
    assert {d["deviceID"] for d in cartella["devices"]} == {"PCPCPCP-AAAA", "TELEFON-BBBB"}
    assert cartella["rescanIntervalS"] == 3600  # le altre impostazioni sono quelle di base di Syncthing
    assert (tmp_path / "Telefono" / ".stignore").read_text(encoding="utf-8").strip() == "(?d).*.tmp"
    assert s.condivisa_con() == ["TELEFON-BBBB"]
    s.condividi(tmp_path / "Telefono", ["TELEFON-BBBB", "TABLETT-CCCC"])  # poi anche il tablet
    assert s.condivisa_con() == ["TELEFON-BBBB", "TABLETT-CCCC"]


def test_si_condivide_solo_con_dispositivi_conosciuti_da_syncthing(tmp_path):
    s = syncthing.Syncthing(SyncthingFinto())
    with pytest.raises(ValueError):
        s.condividi(tmp_path / "Telefono", ["SCONOSC-DDDD"])


def test_un_config_con_dichiarazioni_xml_speciali_viene_rifiutato(tmp_path):
    """Revisione di sicurezza A9: niente DOCTYPE/ENTITY (entità esterne, «miliardo di risate»)."""
    (tmp_path / "config.xml").write_text('<!DOCTYPE x [<!ENTITY a "aaaa">]>' + CONFIG, encoding="utf-8")
    with pytest.raises(syncthing.NonDisponibile):
        syncthing.leggi_accesso(tmp_path / "config.xml")


def test_con_https_si_accetta_solo_il_certificato_di_syncthing(tmp_path):
    """Revisione di sicurezza A9: nessun controllo spento; si fida solo del certificato che Syncthing tiene accanto al config."""
    (tmp_path / "config.xml").write_text(CONFIG.replace('tls="false"', 'tls="true"'), encoding="utf-8")
    base, _ = syncthing.leggi_accesso(tmp_path / "config.xml")
    assert base == "https://127.0.0.1:8384"
    with pytest.raises(syncthing.NonDisponibile):
        syncthing.contesto_tls(tmp_path / "config.xml")  # manca https-cert.pem: non si parla


def test_le_chiamate_a_syncthing_non_passano_da_un_proxy(monkeypatch):
    """Revisione di sicurezza A9: con un proxy di sistema la chiave API andrebbe al proxy: si va sempre diretti."""
    import urllib.request
    monkeypatch.setenv("HTTP_PROXY", "http://proxy-finto:3128")
    apri = syncthing.apri_diretto(None)
    assert not any(isinstance(h, urllib.request.ProxyHandler) and getattr(h, "proxies", {}) for h in getattr(apri, "handlers", []))


@pytest.mark.skipif(sys.platform != "win32", reason="il file nascosto che non si riapre con 'w' è solo di Windows")
def test_si_ricondivide_anche_se_syncthing_ha_nascosto_lo_stignore(tmp_path):
    s = syncthing.Syncthing(SyncthingFinto())
    s.condividi(tmp_path / "Telefono", ["TELEFON-BBBB"])
    stignore = tmp_path / "Telefono" / ".stignore"
    ctypes.windll.kernel32.SetFileAttributesW(str(stignore), 2)  # FILE_ATTRIBUTE_HIDDEN, come fa Syncthing
    s.condividi(tmp_path / "Telefono", ["TELEFON-BBBB", "TABLETT-CCCC"])
    assert s.condivisa_con() == ["TELEFON-BBBB", "TABLETT-CCCC"]
    assert stignore.read_text(encoding="utf-8") == "(?d).*.tmp\n"
