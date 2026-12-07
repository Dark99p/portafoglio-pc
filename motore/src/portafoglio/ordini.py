"""Email di conferma degli ordini: negozio, data, totale e articoli dai dati schema.org (JSON-LD o microdata).

Le email restano sul PC e non si salvano mai: si tengono solo i campi estratti.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from email.message import Message
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any

MASSIMO_ARTICOLI = 20
LUNGHEZZA_ARTICOLO = 120
LUNGHEZZA_TESTO = 6000
# Le email le scrive chiunque: limiti su tutto quello che si analizza.
MASSIMO_HTML = 1_000_000  # caratteri di HTML per parte
MASSIMO_BLOCCO = 200_000  # caratteri per blocco JSON-LD
MASSIMO_BLOCCHI = 20
_VUOTI = {"meta", "link", "img", "br", "hr", "input", "source", "area", "base", "col", "wbr"}
_BLOCCHI = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "table", "ul", "ol", "section", "td"}


@dataclass(frozen=True)
class OrdineGrezzo:
    negozio: str
    data: str  # AAAA-MM-GG
    totale_cent: int
    articoli: list[str] = field(default_factory=list)
    valuta: str = "EUR"


def _parti(messaggio: Message, tipo: str) -> list[str]:
    testi = []
    for parte in messaggio.walk():
        if parte.get_content_type() == tipo and not parte.is_multipart():
            try:
                testi.append(str(parte.get_content()))  # type: ignore[attr-defined]
            except (LookupError, ValueError, AttributeError):
                carico = parte.get_payload(decode=True)
                if isinstance(carico, bytes):
                    testi.append(carico.decode("utf-8", "replace"))
    return testi


def _data_email(messaggio: Message) -> str | None:
    try:
        return parsedate_to_datetime(str(messaggio["Date"])).date().isoformat()
    except (TypeError, ValueError):
        return None


def _centesimi(valore: Any) -> int | None:
    testo = str(valore).strip().replace("€", "").replace("EUR", "").strip()
    if "," in testo and "." not in testo:
        testo = testo.replace(",", ".")
    if len(testo) > 20:
        return None
    try:
        valore = Decimal(testo)
        if not valore.is_finite() or valore.adjusted() > 8:  # niente Infinity/NaN, al massimo centinaia di milioni
            return None
        numero = valore * 100
        return int(numero) if numero == numero.to_integral_value() and numero > 0 else None
    except (ArithmeticError, InvalidOperation):
        return None


def _lista(valore: Any) -> list[Any]:
    if valore is None:
        return []
    return valore if isinstance(valore, list) else [valore]


def _nome(valore: Any) -> str:
    for v in _lista(valore):
        if isinstance(v, dict) and v.get("name"):
            return str(v["name"]).strip()
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _primo(valore: Any) -> Any:
    lista = _lista(valore)
    return lista[0] if lista else None


def _e_ordine(nodo: dict[str, Any]) -> bool:
    return any(str(t).rsplit("/", 1)[-1] == "Order" for t in _lista(nodo.get("@type")))


def _quantita(offerta: dict[str, Any]) -> int:
    for chiave in ("eligibleQuantity", "orderQuantity"):
        q = _primo(offerta.get(chiave))
        q = q.get("value") if isinstance(q, dict) else q
        try:
            return max(1, int(str(q)))
        except (TypeError, ValueError):
            continue
    return 1


def _articoli(nodo: dict[str, Any]) -> list[str]:
    articoli = []
    for offerta in _lista(nodo.get("acceptedOffer")) + _lista(nodo.get("orderedItem")):
        if not isinstance(offerta, dict):
            continue
        cosa = offerta.get("itemOffered") or offerta.get("orderedItem") or offerta
        nome = _nome(cosa)[:LUNGHEZZA_ARTICOLO]
        if nome:
            q = _quantita(offerta)
            articoli.append(f"{nome} (x{q})" if q > 1 else nome)
    return articoli[:MASSIMO_ARTICOLI]


def _ordine_da_nodo(nodo: dict[str, Any], data_email: str | None) -> OrdineGrezzo | None:
    negozio = _nome(nodo.get("merchant")) or _nome(nodo.get("seller")) or _nome(nodo.get("broker"))
    if not negozio:
        return None
    data_ordine = _primo(nodo.get("orderDate"))
    if data_ordine:
        try:
            giorno = date.fromisoformat(str(data_ordine)[:10]).isoformat()
        except ValueError:
            return None
    elif data_email:
        giorno = data_email
    else:
        return None
    dovuto = _primo(nodo.get("totalPaymentDue"))
    valuta = "EUR"
    totale = None
    if isinstance(dovuto, dict):
        totale = _centesimi(dovuto.get("price", dovuto.get("value", "")))
        valuta = str(dovuto.get("priceCurrency") or valuta)
    if totale is None and nodo.get("price") is not None:
        totale = _centesimi(_primo(nodo.get("price")))
    if totale is None:
        return None
    valuta = str(_primo(nodo.get("priceCurrency")) or valuta).strip().upper()
    valuta = valuta if re.fullmatch(r"[A-Z]{3}", valuta) else "?"  # ISO 4217; il resto non si abbina a nessun movimento
    return OrdineGrezzo(negozio[:LUNGHEZZA_ARTICOLO], giorno, totale, _articoli(nodo), valuta)


def _nodi(dati: Any) -> list[dict[str, Any]]:
    """Tutti gli oggetti di un JSON-LD, anche dentro @graph e liste."""
    trovati: list[dict[str, Any]] = []
    da_vedere = [dati]
    while da_vedere and len(trovati) < 200:
        x = da_vedere.pop()
        if isinstance(x, list):
            da_vedere.extend(x)
        elif isinstance(x, dict):
            trovati.append(x)
            da_vedere.extend(_lista(x.get("@graph")))
    return trovati


class _BlocchiJsonLd(HTMLParser):
    """Il contenuto dei <script type="application/ld+json">, senza espressioni regolari sull'HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.blocchi: list[str] = []
        self.dentro = False
        self.attuale: list[str] = []
        self.lunghezza = 0  # contatore progressivo: niente somme ripetute sui pezzi

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and any(k == "type" and (v or "").strip().lower() == "application/ld+json" for k, v in attrs):
            self.dentro, self.attuale, self.lunghezza = True, [], 0

    def handle_data(self, data: str) -> None:
        if self.dentro and self.lunghezza < MASSIMO_BLOCCO:
            self.attuale.append(data)
            self.lunghezza += len(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.dentro:
            self.dentro = False
            if len(self.blocchi) < MASSIMO_BLOCCHI:
                self.blocchi.append("".join(self.attuale)[:MASSIMO_BLOCCO])


def _leggi_json(testo: str) -> Any:
    try:
        return json.loads(unescape(testo) if testo.startswith("&") else testo)
    except (ValueError, RecursionError):
        return None


class _Microdata(HTMLParser):
    """Lettore minimo di microdata: costruisce un dizionario per ogni itemscope."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.radici: list[dict[str, Any]] = []
        self.pila: list[tuple[str, dict[str, Any] | None, str | None]] = []  # (tag, ambito aperto, proprietà testuale)
        self.ambiti: list[dict[str, Any]] = []
        self.testo: list[str] = []
        self.testuali = 0  # quante voci della pila aspettano testo: contarle, non scorrere la pila (revisione 1/11)

    @staticmethod
    def _metti(ambito: dict[str, Any], prop: str, valore: Any) -> None:
        if prop in ambito:
            ambito[prop] = _lista(ambito[prop]) + [valore]
        else:
            ambito[prop] = valore

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        props = a.get("itemprop", "").split()
        nuovo = None
        if "itemscope" in a:
            nuovo = {"@type": a.get("itemtype", "")}
            for prop in props:
                if self.ambiti:
                    self._metti(self.ambiti[-1], prop, nuovo)
            if not props or not self.ambiti:
                self.radici.append(nuovo)
            self.ambiti.append(nuovo)
            props = []
        testuale = None
        if props and self.ambiti:
            valore = a.get("content") or a.get("datetime") or a.get("href") or a.get("src")
            if valore or tag in _VUOTI:
                for prop in props:
                    self._metti(self.ambiti[-1], prop, valore or "")
            else:
                testuale = props[0]
                self.testo = []
        if tag not in _VUOTI:
            self.pila.append((tag, nuovo, testuale))
            self.testuali += testuale is not None

    def handle_data(self, data: str) -> None:
        if self.testuali:
            self.testo.append(data)

    def handle_endtag(self, tag: str) -> None:
        while self.pila:
            aperto, ambito, testuale = self.pila.pop()
            self.testuali -= testuale is not None
            if testuale and self.ambiti:
                self._metti(self.ambiti[-1], testuale, " ".join("".join(self.testo).split()))
            if ambito is not None and self.ambiti:
                self.ambiti.pop()
            if aperto == tag:
                break


def da_schema(messaggio: Message) -> OrdineGrezzo | None:
    """L'ordine descritto con schema.org nell'email (JSON-LD, poi microdata), oppure None."""
    data_email = _data_email(messaggio)
    for html in _parti(messaggio, "text/html"):
        html = html[:MASSIMO_HTML]
        blocchi = _BlocchiJsonLd()
        try:
            blocchi.feed(html)
            blocchi.close()
        except (AssertionError, ValueError):
            pass
        for blocco in blocchi.blocchi:
            dati = _leggi_json(blocco.strip())
            for nodo in _nodi(dati):
                if _e_ordine(nodo) and (ordine := _ordine_da_nodo(nodo, data_email)):
                    return ordine
        lettore = _Microdata()
        try:
            lettore.feed(html)
        except (AssertionError, ValueError, RecursionError):
            continue
        for nodo in _nodi(lettore.radici):
            if _e_ordine(nodo) and (ordine := _ordine_da_nodo(nodo, data_email)):
                return ordine
    return None


class _Testo(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pezzi: list[str] = []
        self.salta = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "head", "title"):
            self.salta += 1
        elif tag in _BLOCCHI:
            self.pezzi.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "head", "title"):
            self.salta = max(0, self.salta - 1)
        elif tag in _BLOCCHI:
            self.pezzi.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.salta:
            self.pezzi.append(data)


def estrai_testo(messaggio: Message) -> str:
    """Il testo dell'email senza HTML, stili, link e immagini (per il modello locale), al massimo 6000 caratteri."""
    lettore = _Testo()
    html = _parti(messaggio, "text/html")
    if html:
        for pezzo in html:
            lettore.feed(pezzo[:MASSIMO_HTML])
        grezzo = "".join(lettore.pezzi)
    else:
        grezzo = "\n".join(_parti(messaggio, "text/plain"))
    grezzo = re.sub(r"https?://\S+", "", grezzo)
    righe = [" ".join(r.split()) for r in grezzo.splitlines()]
    return "\n".join(r for r in righe if r)[:LUNGHEZZA_TESTO]
