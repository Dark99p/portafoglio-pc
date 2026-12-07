"""Regole che assegnano la categoria ai movimenti: "se la descrizione contiene X, allora categoria Y"."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

CATEGORIE: tuple[str, ...] = (
    "Casa e bollette",
    "Spesa alimentare",
    "Acquisti online",
    "Ristoranti e bar",
    "Trasporti",
    "Abbonamenti",
    "Altro",
    "Entrate",
    "Trasferimento tra conti",
)


# Colori della tavola, validati per il daltonismo (palette dataviz). Un colore = una sola categoria.
COLORI_CATEGORIE: dict[str, str] = {
    "Casa e bollette": "#2a78d6",
    "Spesa alimentare": "#eb6834",
    "Acquisti online": "#1baf7a",
    "Ristoranti e bar": "#eda100",
    "Trasporti": "#e87ba4",
    "Abbonamenti": "#008300",
    "Altro": "#a8a49c",
    "Entrate": "#1c5cab",
    "Trasferimento tra conti": "#9aa3b2",
}


@dataclass(frozen=True)
class Regola:
    testo: str
    categoria: str


def _regole(categoria: str, *testi: str) -> list[Regola]:
    return [Regola(t, categoria) for t in testi]


REGOLE_PREDEFINITE: tuple[Regola, ...] = tuple(
    _regole("Spesa alimentare", "Esselunga", "Coop", "Lidl", "Carrefour")
    + _regole("Acquisti online", "Amazon", "Zalando")
    + _regole("Trasporti", "Trenord", "ATM", "Italo", "Trenitalia")
    + _regole("Abbonamenti", "Netflix", "Spotify", "Iliad")
    + _regole("Casa e bollette", "Affitto", "Enel", "A2A")
    + _regole("Ristoranti e bar", "Bar", "Ristorante", "Pizzeria")
    + _regole("Entrate", "Stipendio")
)


def _normalizza(testo: str) -> str:
    return " ".join(testo.casefold().split())


def categoria_per(descrizione: str, regole: Sequence[Regola]) -> str | None:
    """La categoria della prima regola il cui testo compare come parola intera; None = "Da controllare"."""
    testo = _normalizza(descrizione)
    for regola in regole:
        if re.search(rf"(?<!\w){re.escape(_normalizza(regola.testo))}(?!\w)", testo):
            return regola.categoria
    return None
