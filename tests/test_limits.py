"""Truncation behaviour of the --limit flag."""

import tempfile
import unittest
from pathlib import Path

from rssdigest import cli

FEED = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Limit notes</title>
    <item>
      <title>Older item</title>
      <link>https://digest.test/older</link>
      <pubDate>Wed, 02 Oct 2024 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Newer item</title>
      <link>https://digest.test/newer</link>
      <pubDate>Thu, 03 Oct 2024 09:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class LimitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "feed.xml").write_text(FEED, encoding="utf-8")
        (self.root / "feeds.txt").write_text("feed.xml\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_keeps_newest_entry_only(self):
        out = self.root / "digest.md"
        code = cli.run(
            [
                str(self.root / "feeds.txt"),
                "--since",
                "9000d",
                "--limit",
                "1",
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("Newer item", text)
        self.assertNotIn("Older item", text)

    def test_zero_limit_exits_two(self):
        self.assertEqual(cli.run([str(self.root / "feeds.txt"), "--limit", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
