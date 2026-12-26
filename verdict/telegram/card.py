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
WIDTH, SCALE = 760, 2  # CSS pixels, and how many of the picture's stand for each
LARGEST = 10_000  # width and height together: Telegram refuses a larger photo
CSS = """
*{box-sizing:border-box;margin:0}
body{background:#fbfaf7;color:#1d2430;font:400 17px/1.45 Pretendard;font-variant-numeric:tabular-nums;word-break:keep-all;overflow-wrap:anywhere;width:%dpx}
main{padding:28px 30px 24px}
h1{font-size:28px;font-weight:700;letter-spacing:-.01em}
.sub{color:#5f6673;margin-top:2px}
section{margin-top:22px;padding-top:16px;border-top:2px solid #1d2430}
h2{display:flex;justify-content:space-between;align-items:baseline;font-size:20px;font-weight:700;margin-bottom:6px}
h2 span{font-size:24px}
.todo{background:#fde5b3;color:#614220;border-radius:10px;padding:10px 14px;margin:10px 0}
table{width:100%%;border-collapse:collapse;margin:12px 0}
th{font-size:14px;color:#5f6673;font-weight:400;text-align:left;padding:0 6px 6px;border-bottom:1px solid #1d2430}
td{padding:9px 6px;border-bottom:1px solid #e6e3dc;vertical-align:top}
td b{white-space:nowrap}
.num{text-align:right;white-space:nowrap}
td small{display:block;color:#5f6673;font-size:14px;margin-top:2px}
.muted{color:#5f6673}
.facts{display:grid;grid-template-columns:repeat(5,1fr);gap:0 10px;margin:12px 0}
.facts dt{font-size:14px;color:#5f6673;height:20px}
.facts dd{margin:0;font-size:19px}
.facts small{display:block;color:#5f6673;font-size:13px}
h3{font-size:18px;font-weight:700;margin-top:18px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:0 24px;align-items:start;font-size:16px}
.pair table{margin:6px 0}
.pair th,.pair td{padding:0 0 5px}
.pair td{padding-top:5px}
.pair .num{padding-left:14px}
.pair td:first-child{width:100%%;max-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.up{color:#cc2827}
.down{color:#1d60bc}
footer{margin-top:20px;color:#5f6673;font-size:14px}
""" % WIDTH


@dataclass(frozen=True)
class Photo:
    png: bytes
    caption: str


def e(value: object) -> str:
    return html.escape(str(value))


def table(columns: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    """Columns are (label, numeric); cells are HTML already escaped by the caller."""
    head = "".join(f'<th class="{"num" if numeric else ""}">{e(label)}</th>' for label, numeric in columns)
    body = "".join("<tr>" + "".join(f'<td class="{"num" if numeric else ""}">{cell}</td>' for (_, numeric), cell in zip(columns, row, strict=True)) + "</tr>"
                   for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render(cards: list[str]) -> list[bytes]:
    """Each card's HTML body as a PNG. Raises if the browser or the typeface is missing, or if Telegram would refuse the picture."""
    from playwright.sync_api import sync_playwright

    faces = "".join(
        f"@font-face{{font-family:Pretendard;font-weight:{weight};src:url(data:font/woff2;base64,"
        f"{base64.b64encode((FONTS / f'Pretendard-{name}.woff2').read_bytes()).decode()}) format('woff2')}}"
        for name, weight in (("Regular", 400), ("Bold", 700)))
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": WIDTH, "height": 600}, device_scale_factor=SCALE)
            for body in cards:
                body = body.replace("S&amp;P 500", "S&amp;P&nbsp;500")  # one name, never over two lines
                page.set_content(f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>{faces}{CSS}</style></head><body><main>{body}</main></body></html>')
                if not page.evaluate("document.fonts.ready.then(() => document.fonts.check('700 16px Pretendard'))"):
                    raise RuntimeError("Pretendard did not load")
                if (size := SCALE * sum(page.locator("main").bounding_box()[side] for side in ("width", "height"))) > LARGEST:
                    raise RuntimeError(f"{size:,.0f} pixels wide and high, more than the {LARGEST:,} that Telegram takes")
                out.append(page.locator("main").screenshot(type="png"))
        finally:
            browser.close()
    return out
