import socket

import pytest
import yfinance

from verdict.telegram import card


@pytest.fixture(autouse=True)
def _cards_without_a_browser(monkeypatch):
    """Telegram cards are drawn by Chromium; tests read their HTML (as the picture's bytes) and captions."""
    monkeypatch.setattr(card, "render", lambda cards: [card.encode() for card in cards])


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """What a test asks of a source by mistake counts against the limits of the evening's run, and is stored as if it had been wanted."""
    def refuse(*asked, **how):
        raise OSError(f"a test asked the network for something: {asked}")
    real = socket.socket.connect
    monkeypatch.setattr(socket.socket, "connect", lambda own, address: (real if own.family not in (socket.AF_INET, socket.AF_INET6) or address[0] in ("127.0.0.1", "::1", "localhost") else refuse)(own, address))
    for way in ("download", "Ticker"):  # it brings its own connections
        monkeypatch.setattr(yfinance, way, refuse)
