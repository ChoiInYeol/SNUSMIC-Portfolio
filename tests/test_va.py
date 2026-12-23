"""The local CLI and refresh-daily.yml must run the same steps in the same order."""

import importlib
import re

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
    assert not re.search("|".join(re.escape(s.module) for s in cli.STEPS), workflow)
