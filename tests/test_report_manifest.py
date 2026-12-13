"""Collectors run side by side; each save keeps the other collectors' entries."""
import json
import multiprocessing as mp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import report_manifest as rm  # noqa: E402


def entry(school: str, n: int, **extra) -> dict:
    return {"school": school, "pdf_url": f"https://{school}/{n}.pdf", **extra}


def test_merge_replaces_only_the_callers_schools_and_never_drops():
    disk = [entry("smic", 1), entry("ewha", 1), entry("smic", 2)]
    # The caller's copy is stale for ewha and lacks smic/2 (another run added it).
    mine = [entry("smic", 1, file="a.pdf"), entry("ewha", 1, file="stale"), entry("smic", 3)]
    out = rm.merge(disk, mine, {"smic"})
    assert out == [entry("smic", 1, file="a.pdf"), entry("ewha", 1), entry("smic", 2), entry("smic", 3)]


def test_merge_of_a_full_copy_equals_the_copy():
    disk = [entry("smic", 1), entry("ewha", 1)]
    mine = [entry("smic", 1, file="x"), entry("ewha", 1), entry("smic", 2)]
    assert rm.merge(disk, mine, {"smic"}) == mine


def _writer(path: str, school: str) -> None:
    entries = rm.load(Path(path))
    for n in range(40):
        entries.append(entry(school, n))
        rm.save(entries, {school}, Path(path))


def test_concurrent_collectors_keep_every_entry(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text("[]", encoding="utf-8")
    procs = [mp.get_context("spawn").Process(target=_writer, args=(str(path), s)) for s in ("smic", "ewha", "voera")]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
        assert p.exitcode == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved) == 120 and len({e["pdf_url"] for e in saved}) == 120
    assert not path.with_suffix(".lock").exists()
