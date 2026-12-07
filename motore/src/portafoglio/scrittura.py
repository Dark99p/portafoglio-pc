"""Scrittura atomica e durevole: un solo modo, per tutti i file del motore (revisione 1/11).

Prima c'erano cinque copie della stessa idea (file temporaneo + os.replace), senza fsync: dopo un blackout NTFS può
tenere lo scambio dei nomi ma non i dati, e un chiavi.json vuoto rende illeggibile il database. Qui i dati vanno sul
disco prima dello scambio. Il temporaneo ha un nome casuale creato in modo esclusivo (un file piantato prima non viene
riusato), comincia con «.» e finisce in «.tmp», così Syncthing lo ignora (vedi syncthing.py).
"""

import os
import tempfile
from pathlib import Path


def scrivi_atomico(percorso: Path, dati: bytes) -> None:
    """Chi legge trova il file vecchio o quello nuovo intero, mai uno a metà, anche dopo un'interruzione."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    descrittore, temporaneo = tempfile.mkstemp(dir=percorso.parent, prefix=f".{percorso.name}.", suffix=".tmp")
    try:
        with os.fdopen(descrittore, "wb") as f:
            f.write(dati)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporaneo, percorso)
    except BaseException:
        Path(temporaneo).unlink(missing_ok=True)
        raise
