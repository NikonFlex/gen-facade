"""Public metadata only. Cache responses to preserve rankings through API changes."""

import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

here = Path(__file__).parent
cache = Path("tmp/782/crossref")
cache.mkdir(exist_ok=True, parents=True)
seen = set()
with (here / "crossref.tsv").open("w") as results:
    writer = csv.writer(results, delimiter="\t")
    writer.writerow("key family query rank year DOI title venue".split())
    for line in (here / "queries.txt").read_text().splitlines():
        family, *queries = line.split("|")
        for query in queries:
            key = f"C{len(seen) + 1:03}"
            if query in seen:
                raise ValueError(f"Duplicate query: {query}")
            seen.add(query)
            args = {
                "query.title": query,
                "rows": 40,
                "filter": "until-pub-date:2026-12-20",
                "select": "DOI,title,container-title,published,type",
            }
            url = "https://api.crossref.org/works?" + urllib.parse.urlencode(args)
            dest = cache / f"{key}.json"
            try:
                if not dest.exists():
                    time.sleep(1)
                    data = urllib.request.urlopen(url, timeout=22).read()
                    json.loads(data)
                    dest.write_bytes(data)
                hits = json.loads(dest.read_bytes())["message"]["items"]
            except (OSError, ValueError) as err:
                print(key, err, flush=True)
                writer.writerow([key, family, query, "ERROR", "", "", "", ""])
                continue
            for rank, record in enumerate(hits, 1):
                title, venue = [
                    re.sub(r"\s+", " ", " ".join(record.get(field, [])))
                    for field in ("title", "container-title")
                ]
                year = record.get("published", {}).get("date-parts", [[None]])[0][0]
                writer.writerow(
                    [key, family, query, rank, year, record["DOI"].lower(), title, venue]
                )
            print(key, len(hits), flush=True)
            results.flush()
