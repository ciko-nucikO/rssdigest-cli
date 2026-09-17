"""Command line entry point for the RSS digest builder."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .feed import SeenStore, collect, load_feed_list, render_markdown
from .model import Window


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rssdigest",
        description="Build a Markdown digest from local RSS and Atom files.",
    )
    parser.add_argument("feeds", type=Path, help="file listing one feed path per line")
    parser.add_argument("--since", default="24h", help="lookback span such as 90m, 24h or 7d")
    parser.add_argument("--out", type=Path, help="write the digest here instead of stdout")
    parser.add_argument("--limit", type=int, default=40, help="maximum entries kept")
    parser.add_argument("--state", type=Path, help="sqlite file remembering earlier links")
    parser.add_argument("--title", default="RSS digest", help="heading used in the output")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("limit must be positive", file=sys.stderr)
        return 2
    try:
        window = Window.parse(args.since)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        paths = load_feed_list(args.feeds)
    except OSError as exc:
        print(f"cannot read feed list: {exc}", file=sys.stderr)
        return 1
    if not paths:
        print("feed list is empty", file=sys.stderr)
        return 1
    digest = collect(paths, window)
    if args.state is not None:
        store = SeenStore(args.state)
        try:
            digest.items = store.filter_new(digest.items)
        finally:
            store.close()
    digest.items = digest.items[: args.limit]
    text = render_markdown(digest, heading=args.title)
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def main() -> None:
    raise SystemExit(run())
