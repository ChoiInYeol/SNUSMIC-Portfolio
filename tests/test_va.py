"""The local CLI and refresh-daily.yml must run the same steps in the same order."""

import importlib
import re
import subprocess
import sys
import threading

import pytest
import typer

from verdict import cli, lake


def test_cli_steps_exist_and_the_daily_workflow_runs_all_of_them_in_order():
    for step in cli.STEPS:
        assert callable(importlib.import_module(step.module).main), step.module
    workflow = (lake.ROOT / ".github" / "workflows" / "refresh-daily.yml").read_text(encoding="utf-8")
    names = [s.name for s in cli.STEPS]
    ran = []
    for first, last in re.findall(r"uv run va refresh --from (\S+) --to (\S+)", workflow):
        ran += names[names.index(first):names.index(last) + 1]
    assert ran == names
    assert not any(s.module in workflow for s in cli.STEPS)


def test_a_failed_step_ends_the_refresh_unless_its_last_results_can_stand(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(cli, "run_here", lambda module, *args: ran.append(module) or 1)
    monkeypatch.setattr(cli, "STEPS", (cli.Step("market", "a", optional=True), cli.Step("backtest", "b"), cli.Step("ideas", "c")))
    with pytest.raises(typer.Exit):
        cli.refresh(start="market", stop="ideas", send=False, separate=False)
    assert ran == ["a", "b"] and "::warning::market failed" in capsys.readouterr().out


def test_only_the_market_lane_sees_the_token(monkeypatch, capsys):
    monkeypatch.setenv("GH_TOKEN", "secret")
    show = subprocess.Popen
    monkeypatch.setattr(cli.subprocess, "Popen", lambda command, **options: show([sys.executable, "-c", "import os; print(os.environ.get('GH_TOKEN'))"], **options))
    for lane in ("smic", "market"):
        assert cli._lane(lane, (("module",),), (), threading.Lock())
    assert capsys.readouterr().out.split("\n")[:2] == ["[smic] None", "[market] secret"]
