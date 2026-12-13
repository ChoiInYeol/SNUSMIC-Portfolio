"""The local CLI and refresh-daily.yml must run the same scripts in the same order."""
import re

import lake
import va


def test_cli_steps_exist_and_the_daily_workflow_runs_all_of_them_in_order():
    for step in va.STEPS:
        assert (lake.ROOT / "scripts" / step.script).is_file(), step.script
    workflow = (lake.ROOT / ".github" / "workflows" / "refresh-daily.yml").read_text(encoding="utf-8")
    names = [s.name for s in va.STEPS]
    ran = []
    for first, last in re.findall(r"va\.py refresh --from (\S+) --to (\S+)", workflow):
        ran += names[names.index(first):names.index(last) + 1]
    assert ran == names
    assert not re.search(r"python scripts/(%s)" % "|".join(re.escape(s.script) for s in va.STEPS), workflow)
