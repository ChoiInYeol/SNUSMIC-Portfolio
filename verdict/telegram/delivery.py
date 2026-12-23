"""Sending to the owner's Telegram chat: text pages, pictures and receipts, shared by every sender.

A delivery is recorded per recipient and scope only after all of it went out. Missing secrets and API failures
return nonzero. Network exceptions never print token-bearing URLs.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import requests

from verdict import lake
from verdict.prices.store import replace_atomic

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def chunk(lines: list[str], continuation: str) -> list[str]:
    """Keep paragraphs together in short mobile pages, measured in UTF-16 units."""
    remaining = "\n".join(lines).replace("—", " ").replace("·", " ")
    chunks = []
    while remaining:
        units = 0
        end = 0
        items = list(re.finditer(r"(?:^|\n\n)\d+\. ", remaining))
        item_limit = items[5].start() + 2 if len(items) > 5 else len(remaining)
        for char in remaining:
            size = 2 if ord(char) > 0xFFFF else 1
            if units + size > 1400 or end >= item_limit:
                break
            units += size
            end += 1
        if end < len(remaining):
            paragraph = remaining.rfind("\n\n", 0, end)
            line = remaining.rfind("\n", 0, end)
            end = paragraph + 2 if paragraph > 0 else line + 1 if line > 0 else end
        chunks.append(remaining[:end].strip())
        remaining = remaining[end:]
    if len(chunks) <= 1:
        return chunks
    return [f"{continuation if i else ''}{text}\n\n📄 {i + 1}/{len(chunks)}" for i, text in enumerate(chunks)]


def _receipts(receipt: Path) -> dict:
    return json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {"schema_version": "1.0", "delivered": []}


def _receipt_key(scope: str) -> str:
    return hashlib.sha256(f"{scope}:{os.environ.get('TELEGRAM_CHAT_ID', '').strip()}".encode()).hexdigest()


def delivered(scope: str, receipt: Path) -> bool:
    return _receipt_key(scope) in _receipts(receipt)["delivered"]


def deliver(chunks: list, *, scope: str | list[str], receipt: Path, force: bool = False) -> int:
    """Send once per recipient and `scope` (several when one message covers several plans); store hashed
    receipts only after every chunk succeeded.
    A chunk is text or a telegram.card.Photo."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(); chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID required. See docs/PORTFOLIO.md."); return 1
    scopes = [scope] if isinstance(scope, str) else scope
    keys = [_receipt_key(s) for s in scopes]
    receipts = _receipts(receipt)
    if set(keys) <= set(receipts["delivered"]) and not force:
        print("Already delivered for this recipient and scope."); return 0
    for item in chunks:
        try:
            if isinstance(item, str):
                text = item.replace("—", " ").replace("·", " ")
                response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": text, "disable_web_page_preview": True}, timeout=30)
            else:
                response = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", data={"chat_id": chat, "caption": item.caption.replace("—", " ").replace("·", " ")},
                                         files={"photo": ("card.png", item.png, "image/png")}, timeout=60)
            if response.status_code != 200 or response.json().get("ok") is not True:
                print(f"Telegram delivery failed (HTTP {response.status_code})."); return 1
        except (requests.RequestException, ValueError):
            print("Telegram delivery failed; check connection and bot settings."); return 1
    receipts["delivered"] += [key for key in keys if key not in receipts["delivered"]]
    replace_atomic(receipt, lambda fh: json.dump(receipts, fh))
    print(f"Delivered {len(chunks)} message(s) for {", ".join(scopes)}."); return 0


def pictures(card, text) -> list:
    """The picture, or the text when it cannot be drawn (no browser or typeface): a message always goes out."""
    try:
        return card()
    except Exception as error:  # noqa: BLE001 - any drawing failure falls back to text
        print(f"::warning::picture not drawn ({type(error).__name__}: {error}); sending text")
        return text()


def preview(chunks: list) -> None:
    """Dry run: print text and captions, save pictures under artifacts/telegram/preview."""
    folder = lake.ROOT / "artifacts" / "telegram" / "preview"
    for i, item in enumerate(chunks):
        if isinstance(item, str):
            print(item, end="\n\n"); continue
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{dt.datetime.now():%H%M%S}-{i}.png"
        path.write_bytes(item.png)
        print(f"[{path}]\n{item.caption}", end="\n\n")
