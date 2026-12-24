import pytest

from verdict.telegram import card


@pytest.fixture(autouse=True)
def _cards_without_a_browser(monkeypatch):
    """Telegram cards are drawn by Chromium; tests read their HTML (as the picture's bytes) and captions."""
    monkeypatch.setattr(card, "render", lambda cards: [card.encode() for card in cards])
