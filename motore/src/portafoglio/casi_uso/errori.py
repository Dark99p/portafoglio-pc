"""Errori dell'app: il messaggio è già quello da mostrare; il codice HTTP lo sceglie l'adattatore web."""


class ErroreApp(Exception):
    """Una richiesta che l'app rifiuta per una sua regola."""


class NonTrovato(ErroreApp):
    """La cosa chiesta non esiste (categoria, movimento, conto...)."""


class Conflitto(ErroreApp):
    """La richiesta va contro lo stato attuale (nome o colore già usato, categoria protetta...)."""


class NonValido(ErroreApp):
    """La richiesta non ha senso così com'è (testo vuoto, categoria inesistente nel corpo...)."""
