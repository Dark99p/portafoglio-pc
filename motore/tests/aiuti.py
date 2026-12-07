"""Aiuti per i test delle API."""

from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from portafoglio.web import COOKIE_SESSIONE, token_sessione


def cliente(app: FastAPI, **opzioni: Any) -> TestClient:
    """Un client come la finestra dell'app: ha già il cookie di sessione di questo avvio."""
    client = TestClient(app, **opzioni)
    client.cookies.set(COOKIE_SESSIONE, token_sessione(app))
    return client
