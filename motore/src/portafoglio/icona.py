"""Icona del programma (portafoglio stilizzato), disegnata con Pillow: python -m portafoglio.icona <percorso.ico>"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

_FONDO, _PORTAFOGLIO, _CHIUSURA = (15, 23, 42), (13, 148, 136), (241, 245, 249)


def crea_icona(percorso: Path) -> Path:
    lato = 256
    immagine = Image.new("RGBA", (lato, lato), (0, 0, 0, 0))
    d = ImageDraw.Draw(immagine)
    d.rounded_rectangle((8, 8, 248, 248), radius=56, fill=_FONDO)
    d.rounded_rectangle((44, 70, 212, 196), radius=24, fill=_PORTAFOGLIO)  # il portafoglio
    d.rounded_rectangle((44, 70, 212, 102), radius=16, fill=(17, 120, 112))  # la piega in alto
    d.rounded_rectangle((150, 118, 222, 160), radius=14, fill=_CHIUSURA)  # la linguetta
    d.ellipse((174, 130, 192, 148), fill=_PORTAFOGLIO)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    immagine.save(percorso, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return percorso


if __name__ == "__main__":
    print(crea_icona(Path(sys.argv[1])))
