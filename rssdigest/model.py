"""Dataclasses shared by the RSS digest pipeline."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

_SINCE_RE = re.compile(r"^(\d+)\s*([mhd]?)$")
_UNIT_HOURS = {"": 1.0, "h": 1.0, "d": 24.0, "m": 1 / 60}


@dataclass(frozen=True)
class Window:
    """A lookback span expressed in hours."""

    hours: float

    @classmethod
    def parse(cls, raw: str) -> "Window":
        match = _SINCE_RE.match(raw.strip().lower())
        if match is None:
            raise ValueError(f"unrecognised span: {raw!r}")
        amount, unit = match.groups()
        return cls(hours=int(amount) * _UNIT_HOURS[unit])

    def cutoff(self, now: datetime | None = None) -> datetime:
        reference = now or datetime.now(timezone.utc)
        return reference - timedelta(hours=self.hours)


@dataclass(frozen=True)
class Item:
    """One entry pulled from a feed document."""

    feed: str
    title: str
    link: str
    published: datetime | None = None
    summary: str = ""

    @property
    def key(self) -> str:
        basis = (self.link or self.title).strip().lower()
        return basis.split("?", 1)[0].rstrip("/")

    def within(self, cutoff: datetime) -> bool:
        if self.published is None:
            return True
        return self.published >= cutoff


@dataclass
class Digest:
    """Ordered result of one digest run."""

    items: list[Item] = field(default_factory=list)
    skipped_old: int = 0
    skipped_dupe: int = 0
    _seen: set[str] = field(default_factory=set, repr=False)

    def add(self, item: Item) -> bool:
        if item.key in self._seen:
            self.skipped_dupe += 1
            return False
        self._seen.add(item.key)
        self.items.append(item)
        return True

    def sort_newest(self) -> None:
        floor = datetime.min.replace(tzinfo=timezone.utc)
        self.items.sort(key=lambda entry: entry.published or floor, reverse=True)
