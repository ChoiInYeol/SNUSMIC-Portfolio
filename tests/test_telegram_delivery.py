"""A message is recorded as sent only once it was, and nothing secret is printed or stored."""
import requests

import send_telegram_portfolio as sender


def test_a_receipt_stops_repeats_and_a_failure_leaves_none(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    receipt = tmp_path / "delivery.json"

    def fail(*a, **kw):
        raise requests.ConnectionError("token-bearing-url-secret-test-token")
    monkeypatch.setattr(sender.requests, "post", fail)
    assert sender.deliver(["text"], scope="day", receipt=receipt) == 1
    assert not receipt.exists() and "secret-test-token" not in capsys.readouterr().out

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True}
    calls = []
    monkeypatch.setattr(sender.requests, "post", lambda *a, **kw: calls.append(kw) or Response())
    assert sender.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert sender.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert sender.deliver(["one"], scope="next day", receipt=receipt) == 0 and len(calls) == 3
    assert "test-chat" not in receipt.read_text()
