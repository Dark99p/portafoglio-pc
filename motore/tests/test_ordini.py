import email
from email import policy
from email.message import Message
from pathlib import Path

from portafoglio.ordini import OrdineGrezzo, da_schema, estrai_testo

EMAIL = Path(__file__).parent / "file" / "email"


def _apri(nome: str) -> Message:
    return email.message_from_bytes((EMAIL / nome).read_bytes(), policy=policy.default)


def test_json_ld_schema_org():
    assert da_schema(_apri("zalando.eml")) == OrdineGrezzo("Zalando", "2026-10-13", 5999, ["Felpa con cappuccio"], "EUR")


def test_microdata_schema_org():
    assert da_schema(_apri("libreria-microdata.eml")) == OrdineGrezzo(
        "Libreria Prova", "2026-10-07", 1850, ["Romanzo giallo", "Segnalibro"], "EUR"
    )


def test_senza_schema_nessun_ordine_ma_testo_pulito():
    messaggio = _apri("amazon-senza-schema.eml")
    assert da_schema(messaggio) is None
    testo = estrai_testo(messaggio)
    assert "Cavo USB-C 1 metro" in testo and "EUR 9,14" in testo
    assert "<" not in testo and "color:red" not in testo  # niente HTML né stili


def test_testo_senza_link_ne_immagini():
    testo = estrai_testo(_apri("zalando.eml"))
    assert "segreto" not in testo and "pixel" not in testo and "Felpa con cappuccio" in testo


def test_newsletter():
    assert da_schema(_apri("newsletter.eml")) is None


def test_json_ld_rotto_o_strano():
    from email.message import EmailMessage

    for contenuto in ('{"@type": "Order", "price": "abc"}', "non è json", '[{"@type": "Product"}]',
                      '{"@graph": [{"@type": "Order", "merchant": {"name": "X"}, "orderDate": "2026-13-45", "price": "1"}]}'):
        m = EmailMessage()
        m["Date"] = "Tue, 13 Oct 2026 18:22:05 +0200"
        m.set_content(f'<script type="application/ld+json">{contenuto}</script>', subtype="html")
        assert da_schema(m) is None, contenuto


def test_json_ld_in_graph_con_totale_e_quantita():
    from email.message import EmailMessage

    m = EmailMessage()
    m["Date"] = "Tue, 13 Oct 2026 18:22:05 +0200"
    m.set_content('<script type="application/ld+json">{"@graph": [{"@type": "WebPage"}, {"@type": "Order",'
                  ' "seller": {"name": "Negozio"}, "totalPaymentDue": {"price": "20.00", "priceCurrency": "EUR"},'
                  ' "acceptedOffer": {"itemOffered": {"name": "Calzini"}, "eligibleQuantity": {"value": 2}}}]}</script>',
                  subtype="html")
    assert da_schema(m) == OrdineGrezzo("Negozio", "2026-10-13", 2000, ["Calzini (x2)"], "EUR")


def _html(contenuto: str):
    from email.message import EmailMessage

    m = EmailMessage()
    m["Date"] = "Tue, 13 Oct 2026 18:22:05 +0200"
    m.set_content(contenuto, subtype="html")
    return m


def test_importi_ostili_rifiutati():
    for prezzo in ("Infinity", "NaN", "-Infinity", "1e999999", "1e30", "sNaN"):
        nodo = f'{{"@type": "Order", "merchant": {{"name": "X"}}, "price": "{prezzo}"}}'
        assert da_schema(_html(f'<script type="application/ld+json">{nodo}</script>')) is None, prezzo


def test_json_annidato_all_infinito():
    assert da_schema(_html('<script type="application/ld+json">' + "[" * 200_000 + "</script>")) is None


def test_html_ostile_non_rallenta():
    import time

    ostile = '<script type="application/ld+json">' * 20_000 + "x" * 100_000
    inizio = time.perf_counter()
    assert da_schema(_html(ostile)) is None
    assert estrai_testo(_html(ostile)) is not None
    assert time.perf_counter() - inizio < 5


def test_blocco_spezzato_in_mille_pezzi_non_rallenta():
    import time

    inizio = time.perf_counter()
    assert da_schema(_html('<script type="application/ld+json">' + "a&amp;" * 150_000 + "</script>")) is None
    assert time.perf_counter() - inizio < 3


def test_offerta_con_ordine_nell_oggetto_non_e_un_ordine():
    assert da_schema(_apri("offerta-con-ordine.eml")) is None  # e il modello vero la scarta (provato il 26/10)


def test_html_annidato_non_blocca_il_motore():
    # revisione 1/11: con migliaia di tag aperti, ogni pezzo di testo scorreva tutta la pila (tempo quadratico):
    # un'email ostile di 1 MB teneva la CPU occupata per minuti
    import time
    from email.message import EmailMessage

    m = EmailMessage()
    m["Subject"], m["Date"] = "Conferma ordine", "Mon, 26 Oct 2026 10:00:00 +0100"
    m.set_content("<div>" * 60_000 + "<i>x</i>" * 60_000, subtype="html")
    inizio = time.perf_counter()
    assert da_schema(m) is None
    assert time.perf_counter() - inizio < 5


def test_valuta_strana_non_finisce_nel_database():
    # revisione 1/11: priceCurrency arriva dall'email: solo un codice di 3 lettere, altrimenti «?» (e niente abbinamento)
    from email.message import EmailMessage

    m = EmailMessage()
    m["Subject"], m["Date"] = "Conferma ordine", "Mon, 26 Oct 2026 10:00:00 +0100"
    ld = '{"@type": "Order", "merchant": {"name": "Negozio"}, "price": "10.00", "priceCurrency": "' + "X" * 5000 + '"}'
    m.set_content(f'<script type="application/ld+json">{ld}</script>', subtype="html")
    ordine = da_schema(m)
    assert ordine is not None and ordine.valuta == "?"
