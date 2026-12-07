"""Casi d'uso: le regole dell'app, senza web né framework (Clean Architecture, piani/2026-10-26-refactoring-web.md).

Ricevono e restituiscono valori semplici; gli errori sono eccezioni dell'app (`errori.py`), che il motore web traduce
in codici HTTP. Nessun modulo qui dentro importa FastAPI, Pydantic o `portafoglio.web` (lo verifica un test).
"""
