"""Feed parsing helpers."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .model import Item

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
