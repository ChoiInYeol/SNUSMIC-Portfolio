"""Small text repairs shared by the transcriber and the readers."""
from __future__ import annotations

import re

MISSING_IMAGE = re.compile(r"^\s*!\[image\]\(image_\d+\.(?:png|jpe?g|webp)\)\s*$", re.I)


def strip_missing_images(text: str) -> str:
    """--no-images emits placeholders without assets; retain real/external image links."""
    lines, after_placeholder = [], False
    for line in text.splitlines():
        if MISSING_IMAGE.fullmatch(line):
            after_placeholder = True
            continue
        if after_placeholder and not line.strip():
            continue
        after_placeholder = False
        lines.append(line)
    return "\n".join(lines)


def compact_line(line: str) -> str:
    line = line.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    line = re.sub(r"\s+", " ", line)
    # OCR artifact: "161 ,500" → "161,500" (space inserted before thousands comma)
    line = re.sub(r"(\d)\s+,(\d)", r"\1,\2", line)
    return line.strip()


def clean_name(value: str | None) -> str | None:
    if not value:
        return None
    value = re.sub(r"^#+", "", value).strip()
    value = value.strip("| ")
    # Strip leading time-of-day artifacts from OCR/PDF headers: "08:56 슈피겐코리아" → "슈피겐코리아"
    value = re.sub(r"^\d{1,2}:\d{2}\s+", "", value)
    value = re.sub(r"\s+", " ", value)
    # Strip trailing dangling open-bracket / punctuation: "티씨케이(" → "티씨케이"
    value = re.sub(r"[\(\[\{\|,;:\s]+$", "", value)
    if not value or set(value) <= {"-", "|"}:
        return None
    return value
