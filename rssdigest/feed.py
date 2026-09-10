"""Feed parsing, window filtering and Markdown rendering."""

from __future__ import annotations

import sqlite3
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .model import Digest, Item, Window

ATOM = "{http://www.w3.org/2005/Atom}"


def parse_timestamp(raw: str) -> datetime | None:
    text = raw.strip()
    if not text:
        return None
    try:
        stamp = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def _clean(node: ET.Element | None) -> str:
    if node is None or node.text is None:
        return ""
    return " ".join(node.text.split())


def _atom_link(entry: ET.Element) -> str:
    fallback = ""
    for link in entry.findall(f"{ATOM}link"):
        href = link.get("href", "")
        if link.get("rel", "alternate") == "alternate":
            return href
        fallback = fallback or href
    return fallback


def _parse_atom(root: ET.Element, feed_name: str) -> list[Item]:
    items = []
    for entry in root.findall(f"{ATOM}entry"):
        published = entry.find(f"{ATOM}published")
        if published is None:
            published = entry.find(f"{ATOM}updated")
        items.append(
            Item(
                feed=feed_name,
                title=_clean(entry.find(f"{ATOM}title")) or "(untitled)",
                link=_atom_link(entry),
                published=parse_timestamp(_clean(published)),
                summary=_clean(entry.find(f"{ATOM}summary"))[:280],
            )
        )
    return items


def _parse_rss(channel: ET.Element, feed_name: str) -> list[Item]:
    items = []
    for entry in channel.findall("item"):
        items.append(
            Item(
                feed=feed_name,
                title=_clean(entry.find("title")) or "(untitled)",
                link=_clean(entry.find("link")),
                published=parse_timestamp(_clean(entry.find("pubDate"))),
                summary=_clean(entry.find("description"))[:280],
            )
        )
    return items


def parse_document(xml_text: str, feed_name: str) -> list[Item]:
    root = ET.fromstring(xml_text)
    if root.tag == f"{ATOM}feed":
        return _parse_atom(root, feed_name)
    channel = root.find("channel")
    if channel is None:
        raise ValueError(f"{feed_name}: not an RSS or Atom document")
    return _parse_rss(channel, feed_name)


def load_feed_list(path: Path) -> list[Path]:
    base = path.parent
    entries: list[Path] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        entry = Path(line).expanduser()
        entries.append(entry if entry.is_absolute() else base / entry)
    return entries


def collect(paths: list[Path], window: Window, now: datetime | None = None) -> Digest:
    cutoff = window.cutoff(now)
    digest = Digest()
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        try:
            items = parse_document(text, path.stem)
        except (ET.ParseError, ValueError):
            continue
        for item in items:
            if not item.within(cutoff):
                digest.skipped_old += 1
                continue
            digest.add(item)
    digest.sort_newest()
    return digest


def render_markdown(digest: Digest, heading: str = "RSS digest") -> str:
    lines = [f"# {heading}", ""]
    if not digest.items:
        lines.append("_No entries in this window._")
    for item in digest.items:
        stamp = item.published.strftime("%Y-%m-%d %H:%M") if item.published else "undated"
        lines.append(f"- [{item.title}]({item.link}) - {item.feed}, {stamp}")
        if item.summary:
            lines.append(f"  {item.summary}")
    lines.append("")
    lines.append(
        f"{len(digest.items)} entries, {digest.skipped_dupe} duplicates skipped, "
        f"{digest.skipped_old} outside window."
    )
    return "\n".join(lines) + "\n"


class SeenStore:
    """SQLite backed memory of links reported on earlier runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._conn = sqlite3.connect(path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, first_seen TEXT NOT NULL)"
        )

    def filter_new(self, items: list[Item]) -> list[Item]:
        fresh = []
        for item in items:
            try:
                self._conn.execute(
                    "INSERT INTO seen (key, first_seen) VALUES (?, ?)",
                    (item.key, datetime.now(timezone.utc).isoformat(timespec="seconds")),
                )
            except sqlite3.IntegrityError:
                continue
            fresh.append(item)
        self._conn.commit()
        return fresh

    def close(self) -> None:
        self._conn.close()
