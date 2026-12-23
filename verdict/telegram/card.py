"""Telegram messages as one picture each, with a short caption: long text is hard to read in a chat.

A card is a small HTML page rasterized by Playwright's Chromium (the collectors' browser) in Pretendard, the
site's typeface, from node_modules. Colors mirror the light theme in packages/ui/src/styles/globals.css, as
apps/web/lib/telegram/image.tsx does. The senders fall back to their text messages when a card cannot be drawn.
"""
from __future__ import annotations

import base64
import html
from dataclasses import dataclass

from verdict import lake

FONTS = lake.ROOT / "node_modules" / "pretendard" / "dist" / "web" / "static" / "woff2"
WIDTH = 760  # CSS pixels; drawn at twice that
CSS = """
*{box-sizing:border-box;margin:0}
body{background:#fbfaf7;color:#1d2430;font:400 17px/1.45 Pretendard;font-variant-numeric:tabular-nums;width:%dpx}
main{padding:28px 30px 24px}
h1{font-size:28px;font-weight:700;letter-spacing:-.01em}
.sub{color:#5f6673;margin-top:2px}
.lead{font-size:22px;font-weight:700;margin-top:18px}
.stats{display:flex;flex-wrap:wrap;gap:14px 30px;margin-top:18px;padding:14px 0;border-top:2px solid #1d2430;border-bottom:1px solid #e6e3dc}
.stat b{display:block;font-size:21px;font-weight:700}
.stat span{color:#5f6673;font-size:14px}
table{width:100%%;border-collapse:collapse;margin-top:18px}
th{font-size:14px;color:#5f6673;font-weight:400;text-align:left;padding:0 6px 6px;border-bottom:1px solid #1d2430}
td{padding:9px 6px;border-bottom:1px solid #e6e3dc;vertical-align:top}
td b{white-space:nowrap}
.num{text-align:right;white-space:nowrap}
td small{display:block;color:#5f6673;font-size:14px;margin-top:2px}
.up{color:#c8312f}.down{color:#2457b8}.muted{color:#5f6673}
table+.muted{margin-top:10px}
h2{font-size:15px;font-weight:700;margin-top:20px}
ul{padding-left:18px;margin-top:4px;color:#5f6673;font-size:15px}
footer{margin-top:20px;color:#5f6673;font-size:14px}
""" % WIDTH


@dataclass(frozen=True)
class Photo:
    png: bytes
    caption: str


def e(value: object) -> str:
    return html.escape(str(value))


def tone(value: float | None) -> str:
    return "" if not value else "up" if value > 0 else "down"


def stats(items: list[tuple[str, str, str]]) -> str:
    """(label, value, tone) blocks in one row."""
    return '<div class="stats">' + "".join(f'<div class="stat"><span>{e(k)}</span><b class="{t}">{e(v)}</b></div>' for k, v, t in items) + "</div>"


def table(columns: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    """Columns are (label, numeric); cells are HTML already escaped by the caller."""
    head = "".join(f'<th class="{"num" if numeric else ""}">{e(label)}</th>' for label, numeric in columns)
    body = "".join("<tr>" + "".join(f'<td class="{"num" if numeric else ""}">{cell}</td>' for (_, numeric), cell in zip(columns, row, strict=True)) + "</tr>"
                   for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def won(value: float, sign: bool = False) -> str:
    """Korean money: 2억 6,561만원, 8만 8,791원."""
    prefix = ("+" if value > 0 else "−" if value < 0 else "") if sign else ("−" if value < 0 else "")
    v = round(abs(value))
    eok, man, rest = v // 100_000_000, v // 10_000 % 10_000, v % 10_000
    if eok:
        text = f"{eok:,}억" + (f" {man:,}만" if man else "")
    elif man:
        text = f"{man:,}만" + (f" {rest:,}" if rest and man < 100 else "")
    else:
        text = f"{rest:,}"
    return f"{prefix}{text}원"


def pct(value: float | None, digits: int = 2) -> str:
    return "-" if value is None else f"{value:+.{digits}f}%".replace("-", "−")


def render(cards: list[str]) -> list[bytes]:
    """Each card's HTML body as a PNG. Raises if the browser or the typeface is missing."""
    from playwright.sync_api import sync_playwright

    faces = "".join(
        f"@font-face{{font-family:Pretendard;font-weight:{weight};src:url(data:font/woff2;base64,"
        f"{base64.b64encode((FONTS / f'Pretendard-{name}.woff2').read_bytes()).decode()}) format('woff2')}}"
        for name, weight in (("Regular", 400), ("Bold", 700)))
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": WIDTH, "height": 600}, device_scale_factor=2)
            for body in cards:
                page.set_content(f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>{faces}{CSS}</style></head><body><main>{body}</main></body></html>')
                if not page.evaluate("document.fonts.ready.then(() => document.fonts.check('700 16px Pretendard'))"):
                    raise RuntimeError("Pretendard did not load")
                out.append(page.locator("main").screenshot(type="png"))
        finally:
            browser.close()
    return out
