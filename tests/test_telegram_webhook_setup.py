import pytest

from verdict.telegram import refreshed, webhook


@pytest.fixture
def env(monkeypatch, tmp_path):
    values = {"TELEGRAM_BOT_TOKEN": "secret-bot", "TELEGRAM_CHAT_ID": "123", "VERCEL_TOKEN": "secret-vercel",
              "VERCEL_PROJECT_ID": "prj_test", "VERCEL_ORG_ID": "team_test", "GITHUB_REPOSITORY": "owner/repo",
              "TELEGRAM_ACTIONS_TOKEN": "secret-actions", "GITHUB_TOKEN": "ephemeral-gh-token", "READ_ONLY": "false"}
    for key, value in values.items(): monkeypatch.setenv(key, value)
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_ALLOWED_CHAT_IDS", raising=False)
    monkeypatch.setattr(webhook, "BUILD", tmp_path)


def test_missing_dispatch_secret_fails_before_any_configuration(env, monkeypatch):
    monkeypatch.delenv("TELEGRAM_ACTIONS_TOKEN")
    monkeypatch.setattr(webhook, "api", lambda *a, **kw: pytest.fail("must not change production"))
    with pytest.raises(ValueError, match="TELEGRAM_ACTIONS_TOKEN"):
        webhook.main()


def test_nothing_changes_without_a_build_to_deploy(env, monkeypatch, tmp_path):
    monkeypatch.setattr(webhook, "BUILD", tmp_path / "missing")
    monkeypatch.setattr(webhook, "api", lambda *a, **kw: pytest.fail("must not change production"))
    with pytest.raises(ValueError, match="build"):
        webhook.main()


def test_setup_uses_production_only_secrets_and_registers_after_a_verified_deployment(env, monkeypatch, capsys):
    calls = []
    def api(method, url, **kw):
        calls.append((url, kw))
        if url.endswith("getChat"): return {"ok": True, "result": {"type": "private"}}
        if url == "https://api.github.com/repos/owner/repo": return {"id": 123}
        if "/v9/projects/" in url: return {"name": "verdict-archive"}
        return {"ok": True}
    monkeypatch.setattr(webhook, "api", api)
    monkeypatch.setattr(webhook, "deploy", lambda token: calls.append(("deploy", {})))
    assert webhook.main() == 0
    order = [url for url, _ in calls]
    assert max(i for i, url in enumerate(order) if url.endswith("/env")) < order.index("deploy") < order.index(webhook.WEBHOOK_URL)
    env_calls = [kw["json"] for url, kw in calls if url.endswith("/env")]
    assert all(e["type"] == "sensitive" and e["target"] == ["production"] for e in env_calls)
    assert next(e["value"] for e in env_calls if e["key"] == "TELEGRAM_ACTIONS_TOKEN") == "secret-actions"
    assert not any(e["value"] == "ephemeral-gh-token" for e in env_calls)
    probe = next(i for i, (url, _) in enumerate(calls) if url == webhook.WEBHOOK_URL)
    register = next(i for i, (url, _) in enumerate(calls) if url.endswith("setWebhook"))
    assert probe < register
    assert calls[register][1]["json"]["max_connections"] == 1
    assert calls[register][1]["json"]["allowed_updates"] == ["message", "callback_query"], "without the second no button under a picture works"
    menus = [kw["json"] for url, kw in calls if url.endswith("setMyCommands")]
    assert not any(c["command"] == "refresh" for c in menus[0]["commands"])
    assert menus[1]["scope"] == {"type": "chat", "chat_id": "123"}
    assert any(c["command"] == "refresh" for c in menus[1]["commands"])
    output = capsys.readouterr().out
    assert "secret-actions" not in output and "secret-bot" not in output and "secret-vercel" not in output


def test_a_failed_refresh_is_not_answered_as_done(env, monkeypatch):
    monkeypatch.setenv("TELEGRAM_REQUEST_ID", "456")
    monkeypatch.setenv("REFRESH_RESULT", "failure")
    monkeypatch.setenv("GITHUB_RUN_ID", "1234")
    calls = []
    monkeypatch.setattr(refreshed, "deliver", lambda chunks, **kw: calls.append(chunks) or 0)
    assert refreshed.main() == 0
    assert len(calls[0]) == 1 and "실패했습니다" in calls[0][0] and "마쳤습니다" not in calls[0][0]


@pytest.mark.parametrize("result", ["failure", "cancelled"])
def test_scheduled_refresh_failures_alert_without_a_telegram_request(env, monkeypatch, result):
    monkeypatch.delenv("TELEGRAM_REQUEST_ID", raising=False)
    monkeypatch.setenv("REFRESH_RESULT", result)
    monkeypatch.setenv("GITHUB_RUN_ID", "1234")
    monkeypatch.setattr(refreshed.lake, "GOLD_IDEAS", None)  # a failed run has no new close to name
    calls = []
    monkeypatch.setattr(refreshed, "deliver", lambda chunks, **kw: calls.append((chunks, kw)) or 0)
    assert refreshed.main() == 0
    assert len(calls) == 1 and calls[0][1]["scope"] == "refresh-run:1234"
    assert "https://github.com/owner/repo/actions/runs/1234" in calls[0][0][0]


def test_failure_alert_names_the_failed_step_and_a_skipped_fallback_is_silent(env, monkeypatch):
    monkeypatch.delenv("TELEGRAM_REQUEST_ID", raising=False)
    monkeypatch.setenv("GITHUB_RUN_ID", "1234")
    calls = []
    monkeypatch.setattr(refreshed, "deliver", lambda chunks, **kw: calls.append(chunks) or 0)
    monkeypatch.setenv("REFRESH_RESULT", "skipped")
    assert refreshed.main() == 0 and calls == []
    monkeypatch.setenv("REFRESH_RESULT", "failure")
    monkeypatch.setenv("FAILED_STEP", "Rebuild strategy research and accounts")
    assert refreshed.main() == 0
    assert "멈춘 단계: Rebuild strategy research and accounts" in calls[0][0]


def test_unconfigured_scheduled_failure_warns_without_attempting_delivery(env, monkeypatch, capsys):
    monkeypatch.delenv("TELEGRAM_REQUEST_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    monkeypatch.setenv("REFRESH_RESULT", "failure")
    monkeypatch.setenv("GITHUB_RUN_ID", "1234")
    monkeypatch.setattr(refreshed, "deliver", lambda *a, **kw: pytest.fail("not configured"))
    assert refreshed.main() == 0
    assert "::warning::" in capsys.readouterr().out
