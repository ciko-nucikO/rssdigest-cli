"""Tests for the digest model, feed parsing and CLI."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from rssdigest import cli
from rssdigest.feed import collect, parse_document, parse_timestamp, render_markdown
from rssdigest.model import Digest, Item, Window

RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Local notes</title>
    <item>
      <title>First post</title>
      <link>https://digest.test/first?utm_source=rss</link>
      <pubDate>Wed, 02 Oct 2024 09:00:00 GMT</pubDate>
      <description>Opening summary</description>
    </item>
    <item>
      <title>Second post</title>
      <link>https://digest.test/second</link>
      <pubDate>Thu, 03 Oct 2024 09:00:00 GMT</pubDate>
      <description>Later summary</description>
    </item>
  </channel>
</rss>
"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom notes</title>
  <entry>
    <title>Atom entry</title>
    <link rel="alternate" href="https://digest.test/atom"/>
    <updated>2024-10-04T08:00:00Z</updated>
    <summary>Atom summary</summary>
  </entry>
</feed>
"""


class WindowTest(unittest.TestCase):
    def test_parses_suffixes(self):
        self.assertEqual(Window.parse("24h").hours, 24.0)
        self.assertEqual(Window.parse("7d").hours, 168.0)
        self.assertEqual(Window.parse("12").hours, 12.0)
        self.assertAlmostEqual(Window.parse("90m").hours, 1.5)

    def test_rejects_unknown_span(self):
        with self.assertRaises(ValueError):
            Window.parse("soon")

    def test_cutoff_subtracts_hours(self):
        now = datetime(2024, 10, 5, tzinfo=timezone.utc)
        self.assertEqual(Window.parse("2d").cutoff(now), datetime(2024, 10, 3, tzinfo=timezone.utc))


class ItemTest(unittest.TestCase):
    def test_key_ignores_query_and_case(self):
        left = Item(feed="a", title="x", link="HTTPS://Digest.test/Post/?utm=1")
        right = Item(feed="b", title="y", link="https://digest.test/Post")
        self.assertEqual(left.key, right.key)

    def test_undated_items_stay_in_window(self):
        cutoff = datetime(2024, 10, 5, tzinfo=timezone.utc)
        self.assertTrue(Item(feed="a", title="x", link="y").within(cutoff))


class DigestTest(unittest.TestCase):
    def test_duplicates_are_counted(self):
        digest = Digest()
        first = Item(feed="a", title="one", link="https://digest.test/one")
        twin = Item(feed="b", title="one again", link="https://digest.test/one/")
        self.assertTrue(digest.add(first))
        self.assertFalse(digest.add(twin))
        self.assertEqual(digest.skipped_dupe, 1)
        self.assertEqual(len(digest.items), 1)

    def test_sort_newest_first(self):
        digest = Digest()
        digest.add(Item(feed="a", title="old", link="o", published=datetime(2024, 1, 1, tzinfo=timezone.utc)))
        digest.add(Item(feed="a", title="new", link="n", published=datetime(2024, 5, 1, tzinfo=timezone.utc)))
        digest.sort_newest()
        self.assertEqual([entry.title for entry in digest.items], ["new", "old"])


class ParseTest(unittest.TestCase):
    def test_rss_items(self):
        items = parse_document(RSS, "notes")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].title, "First post")
        self.assertEqual(items[0].summary, "Opening summary")

    def test_atom_entry_uses_updated(self):
        items = parse_document(ATOM, "atom")
        self.assertEqual(items[0].link, "https://digest.test/atom")
        self.assertEqual(items[0].published, datetime(2024, 10, 4, 8, tzinfo=timezone.utc))

    def test_timestamp_fallback(self):
        self.assertIsNone(parse_timestamp("not a date"))

    def test_render_has_summary_line(self):
        digest = Digest()
        digest.add(Item(feed="notes", title="First post", link="https://digest.test/first"))
        text = render_markdown(digest, heading="Morning")
        self.assertIn("# Morning", text)
        self.assertIn("1 entries, 0 duplicates skipped", text)


class CollectTest(unittest.TestCase):
    def test_old_entries_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            feed = Path(tmp) / "notes.xml"
            feed.write_text(RSS, encoding="utf-8")
            now = datetime(2024, 10, 3, 12, tzinfo=timezone.utc)
            digest = collect([feed], Window.parse("12h"), now=now)
            self.assertEqual([entry.title for entry in digest.items], ["Second post"])
            self.assertEqual(digest.skipped_old, 1)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "feed.xml").write_text(RSS, encoding="utf-8")
        (self.root / "feeds.txt").write_text("# local mirrors\nfeed.xml\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_digest_file(self):
        out = self.root / "digest.md"
        code = cli.run([str(self.root / "feeds.txt"), "--out", str(out), "--since", "9000d"])
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("Second post", text)
        self.assertIn("First post", text)

    def test_rejects_bad_limit(self):
        self.assertEqual(cli.run([str(self.root / "feeds.txt"), "--limit", "0"]), 2)

    def test_rejects_bad_span(self):
        self.assertEqual(cli.run([str(self.root / "feeds.txt"), "--since", "soon"]), 2)


if __name__ == "__main__":
    unittest.main()
