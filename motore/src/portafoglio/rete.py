"""Richieste HTTP del motore senza redirect (review 26/10, punto 2).

urllib segue i 3xx da solo e copia le intestazioni, anche Authorization, verso qualunque host. Il motore parla
solo con indirizzi già controllati (Enable Banking, Ollama locale): un redirect diventa un errore HTTP 3xx.
"""

import urllib.request
from typing import Any


class _NessunRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *argomenti: Any, **opzioni: Any) -> None:
        return None  # urllib allora solleva HTTPError con il codice 3xx


apri = urllib.request.build_opener(_NessunRedirect).open
