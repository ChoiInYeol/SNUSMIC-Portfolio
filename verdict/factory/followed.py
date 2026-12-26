"""The strategies that the site, the evening message and the bot follow, side by side. Which of them to buy is the reader's choice."""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from verdict import lake
from verdict.factory import spec


@dataclass(frozen=True)
class Followed:
    key: str                  # its name in the files, the records and the bot; site/catalog.py says what people read
    file: str                 # strategies/{file}.toml
    against: tuple[str, str]  # the indexes that its record stands beside; its lead is measured over the first
    folder: str = ""          # of its records and its backtest; dual momentum's lie where they did when it was the only one

    @functools.cached_property
    def spec(self) -> spec.Spec:
        return spec.load(self.file)

    @functools.cached_property
    def plan(self) -> spec.Plan:
        return self.spec.plan()

    @property
    def markets(self) -> tuple[str, ...]:
        """The countries whose shares it buys. A close of the first decides, and its next open is the last one to trade at."""
        return ("US",) if self.plan.universe == "US" else ("KR", "US")

    @property
    def index(self) -> dict[str, str]:
        """What the shares of each of these countries are compared with."""
        return dict(zip(self.markets, self.against))

    @property
    def log(self) -> Path:
        """What it decided each evening, {as_of}.json, never changed."""
        return lake.GOLD_IDEAS_LOG / self.folder

    @property
    def backtest(self) -> Path:
        return lake.GOLD_BACKTEST.with_name(f"backtest-{self.folder}.json") if self.folder else lake.GOLD_BACKTEST


TOP3 = Followed("top3", "us-top3", ("NASDAQ100", "SP500"), "top3")
DUAL = Followed("dual", "dual-momentum", ("KOSPI", "SP500"))
FOLLOWED = (TOP3, DUAL)  # in the order of the pages and the messages
