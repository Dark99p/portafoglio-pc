"""Importi in centesimi interi: mai float per i soldi."""

import re

_MENO = "-−"  # meno normale e meno tipografico (U+2212)
_FORMATO = re.compile(r"^([+\-−]?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?$")


class ImportoNonValido(ValueError):
    """Il testo non è un importo scritto all'italiana."""


def leggi_importo(testo: str) -> int:
    """Converte "-1.234,56 €" in -123456 centesimi."""
    pulito = testo.replace("€", "").replace(" ", "").replace(" ", "")
    trovato = _FORMATO.match(pulito)
    if not trovato:
        raise ImportoNonValido(f"Importo non valido: {testo!r}")
    segno, interi, decimali = trovato.groups()
    if len(interi.replace(".", "")) > 13:  # oltre mille miliardi: non è un movimento, e SQLite non lo conterrebbe
        raise ImportoNonValido(f"Importo non valido: {testo!r}")
    centesimi = int(interi.replace(".", "")) * 100 + int((decimali or "0").ljust(2, "0"))
    return -centesimi if segno and segno in _MENO else centesimi


def scrivi_importo(centesimi: int, segno: bool = False) -> str:
    """Converte -123456 in "-1.234,56 €"; con segno=True usa "+" e il meno tipografico."""
    assoluto = abs(centesimi)
    interi = f"{assoluto // 100:,}".replace(",", ".")
    testo = f"{interi},{assoluto % 100:02d} €"
    if centesimi < 0:
        return ("−" if segno else "-") + testo
    return ("+" if segno and centesimi > 0 else "") + testo
