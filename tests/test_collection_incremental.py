from types import SimpleNamespace

import pytest
import requests

from verdict import lake
from verdict.collect import ewha, kuvic, pdfs, star, voera, yig
from verdict.collect.manifest import transcription_complete, transcription_version


@pytest.fixture
def transcribed(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_MARKDOWN", tmp_path / "markdown")
    row = {"school": "smic", "pdf_url": "http://example.test/report.pdf", "file": str(tmp_path / "missing.pdf"), "sha256": "a" * 64, "error": None}
    md = lake.SILVER_MARKDOWN / "smic" / "missing.md"
    md.parent.mkdir(parents=True)
    md.write_text(f"<!-- kordoc {transcription_version()} ocr_pages= -->\n\n" + "Verified report body " * 20, encoding="utf-8")
    return row, md


def test_only_current_nonempty_manifest_backed_transcription_counts_as_complete(transcribed):
    row, md = transcribed
    assert transcription_complete(row)
    assert not transcription_complete({**row, "sha256": None})
    assert not transcription_complete({**row, "error": "failed source"})
    md.write_text("<!-- kordoc old-version ocr_pages= -->\n\n" + "old body " * 20, encoding="utf-8")
    assert not transcription_complete(row)
    md.write_text(f"<!-- kordoc {transcription_version()} ocr_pages= -->\n", encoding="utf-8")
    assert not transcription_complete(row)


def test_completed_transcript_skips_pdf_download_on_a_fresh_runner(transcribed, monkeypatch):
    row, _ = transcribed
    monkeypatch.setattr(pdfs, "polite_get", lambda *a, **kw: pytest.fail("completed transcript must not download its missing PDF"))
    pdfs.download_pdf({"pdf_url": row["pdf_url"]}, [row], {row["pdf_url"]: row}, {})


def test_incremental_yig_walk_stops_at_the_newest_known_post(monkeypatch):
    asked = []

    class Response:
        status_code = 404
        url = ""
        text = ""

    monkeypatch.setattr(yig, "yig_latest_id", lambda: 9)
    monkeypatch.setattr(yig, "polite_get", lambda url: asked.append(url) or Response())
    yig.collect_yig(None, {"yig-7", "yig-6"})  # yig-5 and below: older, never asked again
    assert [u.rsplit("/", 1)[-1] for u in asked] == ["9", "8"]
    asked.clear()
    yig.collect_yig(None, {"yig-7", "yig-5"})  # yig-6 failed when its turn came
    assert [u.rsplit("/", 1)[-1] for u in asked] == ["9", "8", "6"]
    asked.clear()
    yig.collect_yig(None, None)  # --full walks every post
    assert len(asked) == 9


def test_incremental_kuvic_listing_stops_after_a_fully_known_page(monkeypatch):
    asked = []

    def page(url):
        asked.append(url)
        n = int(url.rsplit("=", 1)[1])

        class Response:
            text = (f'<div role="listitem"><a href="https://x/_files/ugd/p{n}.pdf">pdf</a></div>')
        return Response()

    monkeypatch.setattr(kuvic, "polite_get", page)
    entries = kuvic.collect_kuvic(None, {"https://x/_files/ugd/p1.pdf"})
    assert [e["pdf_url"] for e in entries] == ["https://x/_files/ugd/p1.pdf"] and len(asked) == 1
    asked.clear()
    kuvic.collect_kuvic(None, set())  # nothing known: the next page is read
    assert len(asked) > 1


@pytest.mark.parametrize("answer", ["<html>under maintenance</html>", requests.ConnectionError("down")], ids=["nothing listed", "no answer"])
@pytest.mark.parametrize("collect", [lambda: star.collect_star(None), lambda: kuvic.collect_kuvic(None), lambda: ewha.collect_ewha(None, False)], ids=["star", "kuvic", "ewha"])
def test_a_list_that_cannot_be_read_fails_its_collector(monkeypatch, collect, answer):
    def get(url, **kwargs):
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=answer, raise_for_status=lambda: None)
    for club in (star, kuvic, ewha):
        monkeypatch.setattr(club, "polite_get", get)
    with pytest.raises((RuntimeError, requests.RequestException)):
        collect()


@pytest.mark.parametrize(("answers", "listed"), [
    ([(200, ""), (502, ""), (200, "/forum/view/9")], True),
    ([(200, ""), (200, ""), (200, "")], False),
    ([(403, "")], False),  # refused: not asked again
])
def test_an_empty_voera_list_is_asked_for_again_unless_refused(monkeypatch, answers, listed):
    monkeypatch.setattr(voera.time, "sleep", lambda seconds: None)

    class Page:
        def goto(self, url, **kwargs):
            status, self.text = answers.pop(0)
            return SimpleNamespace(status=status)
        def content(self): return self.text
        def title(self): return ""

    if listed:
        voera.open_list(Page())
    else:
        with pytest.raises(RuntimeError):
            voera.open_list(Page())
    assert not answers
