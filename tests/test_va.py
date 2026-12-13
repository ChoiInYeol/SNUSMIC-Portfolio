"""The local CLI and refresh-daily.yml must run the same scripts in the same order."""
import re

import lake
import va


def test_cli_steps_exist_and_follow_the_daily_workflow_order():
    for step in va.STEPS:
        assert (lake.ROOT / "scripts" / step.script).is_file(), step.script
    workflow = (lake.ROOT / ".github" / "workflows" / "refresh-daily.yml").read_text(encoding="utf-8")
    ran = [m for m in re.findall(r"scripts/(\w+\.py)", workflow) if m in {s.script for s in va.STEPS}]
    ran = list(dict.fromkeys(ran))  # first occurrence (the reports step has a retry line)
    assert ran == [s.script for s in va.STEPS]
