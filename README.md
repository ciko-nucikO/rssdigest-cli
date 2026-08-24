# rssdigest-cli

Collects RSS and Atom entries from a list of local feed files into one compact
Markdown digest. Links are canonicalised so the same story from two mirrors is
only listed once, and anything older than the lookback window is dropped.

python -m rssdigest.cli feeds.txt --since 24h --out digest.md

`feeds.txt` holds one path per line, relative to the list itself; blank lines
and `#` comments are ignored. `--since` accepts `90m`, `24h`, `7d` or a bare
hour count.

Tests: `python -m unittest discover -s tests`
