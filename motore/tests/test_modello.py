import json

from portafoglio.modello import estrai_con_modello
from portafoglio.ordini import OrdineGrezzo

TESTO = "Grazie per il tuo ordine, Utente!\nArticoli:\nCavo USB-C 1 metro\nTotale ordine: EUR 9,14\nData ordine: 19 ottobre 2026"


class Ollama:
    def __init__(self, risposta: object = None, spento: bool = False) -> None:
        self.risposta, self.spento = risposta, spento
        self.chieste: list[tuple[str, dict]] = []

    def __call__(self, url: str, corpo: bytes) -> bytes:
        self.chieste.append((url, json.loads(corpo)))
        if self.spento:
            raise OSError("connessione rifiutata")
        testo = self.risposta if isinstance(self.risposta, str) else json.dumps(self.risposta)
        return json.dumps({"response": testo, "done": True}).encode()


def test_ordine_letto_dal_modello():
    ollama = Ollama({"ordine": True, "negozio": "Amazon", "data": "2026-10-19", "totale": 9.14, "valuta": "EUR",
                     "articoli": ["Cavo USB-C 1 metro"]})
    assert estrai_con_modello(TESTO, "2026-10-19", trasporto=ollama) == OrdineGrezzo(
        "Amazon", "2026-10-19", 914, ["Cavo USB-C 1 metro"], "EUR")
    url, corpo = ollama.chieste[0]
    assert url == "http://127.0.0.1:11434/api/generate"
    assert corpo["format"] == "json" and corpo["stream"] is False and corpo["options"]["temperature"] == 0
    assert TESTO in corpo["prompt"]


def test_non_e_un_ordine():
    assert estrai_con_modello("Saldi!", "2026-10-15", trasporto=Ollama({"ordine": False})) is None


def test_risposte_assurde_scartate():
    buone = {"ordine": True, "negozio": "Amazon", "data": "2026-10-19", "totale": 9.14, "articoli": ["Cavo"]}
    for cambio in ({"totale": -3}, {"totale": "tanti"}, {"totale": 1e9}, {"data": "ieri"}, {"data": "2031-01-01"},
                   {"negozio": ""}, {"articoli": "Cavo"}):
        assert estrai_con_modello(TESTO, "2026-10-19", trasporto=Ollama({**buone, **cambio})) is None, cambio
    assert estrai_con_modello(TESTO, "2026-10-19", trasporto=Ollama("non è json {")) is None


def test_articoli_tagliati():
    lunghi = {"ordine": True, "negozio": "N", "data": "2026-10-19", "totale": "9.14", "articoli": ["x" * 500] * 50}
    ordine = estrai_con_modello(TESTO, "2026-10-19", trasporto=Ollama(lunghi))
    assert ordine is not None and len(ordine.articoli) == 20 and len(ordine.articoli[0]) == 120


def test_ollama_spento():
    assert estrai_con_modello(TESTO, "2026-10-19", trasporto=Ollama(spento=True)) is None


def test_negozio_dal_mittente_se_il_modello_copia_il_segnaposto():
    ollama = Ollama({"ordine": True, "negozio": "nome del negozio", "data": "2026-10-19", "totale": 9.14, "articoli": ["Cavo"]})
    ordine = estrai_con_modello(TESTO, "2026-10-19", mittente="Amazon Prova <conferma@amazon-prova.example>", trasporto=ollama)
    assert ordine is not None and ordine.negozio == "Amazon Prova"
    prompt = ollama.chieste[0][1]["prompt"]
    assert "Amazon Prova" in prompt and "nome del negozio" not in prompt


def test_negozio_dal_dominio_se_il_mittente_non_ha_nome():
    ollama = Ollama({"ordine": True, "negozio": "", "data": "2026-10-19", "totale": 9.14, "articoli": []})
    ordine = estrai_con_modello(TESTO, "2026-10-19", mittente="conferma@shop.amazon-prova.example", trasporto=ollama)
    assert ordine is not None and ordine.negozio == "amazon-prova"
