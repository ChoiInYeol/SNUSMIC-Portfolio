"""The local CLI and refresh-daily.yml must run the same scripts in the same order."""
import re

import lake
import va


def test_cli_steps_exist_and_follow_the_daily_workflow_order():
    for step in va.STEPS:
        assert (lake.ROOT / "scripts" / step.script).is_file(), step.script
    workflow = (lake.ROOT / ".github" / "workflows" / "refresh-daily.yml").read_text(encoding="utf-8")
    ran = re.findall(r"uv run python scripts/(\w+\.py)([^\n]*)", workflow)
    ran = [(script, args.split()) for script, args in ran if script in {s.script for s in va.STEPS}]
    assert ran == [(s.script, [a for a in s.args if a != "--dry-run"]) for s in va.STEPS]
