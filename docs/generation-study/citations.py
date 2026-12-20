"""Crossref reference lists from selected titles. Cache one file per DOI."""

import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

here = Path(__file__).parent
cache = Path("tmp/782/refs")
cache.mkdir(exist_ok=True, parents=True)


def fetch(doi):
    dest = cache / (urllib.parse.quote(doi, safe="") + ".json")
    if not dest.exists():
        time.sleep(1.05)
        url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
        data = urllib.request.urlopen(url, timeout=18).read()
        json.loads(data)
        dest.write_bytes(data)
    return json.loads(dest.read_bytes())["message"]


def explore():
    with (here / "seeds.tsv").open() as stream:
        queue = [(r["key"], r["doi"]) for r in csv.DictReader(stream, delimiter="\t")]
    parents = {doi for _, doi in queue}
    graph = {}
    seen = set()
    with (here / "citations.tsv").open("w") as stream:
        out = csv.writer(stream, delimiter="\t")
        out.writerow(["key", "doi", "year", "title", "refs", "with_doi", "has_abstract", "status"])
        for n, (key, doi) in enumerate(queue):
            try:
                work = fetch(doi)
            except (OSError, ValueError) as err:
                out.writerow([key, doi, "", "", "", "", "", str(err)])
                continue
            refs = work.get("reference", [])
            graph[doi] = sorted({r["DOI"].lower() for r in refs if "DOI" in r})
            title = re.sub(r"\s+", " ", " ".join(work.get("title", [])))
            out.writerow(
                [
                    key,
                    doi,
                    work["published"]["date-parts"][0][0],
                    title,
                    len(refs),
                    len(graph[doi]),
                    bool(work.get("abstract")),
                    "ok",
                ]
            )
            stream.flush()
            if n == len(parents) - 1:
                for child in sorted({c for v in graph.values() for c in v} - parents):
                    if sum(child in v for v in graph.values()) >= 3:
                        queue.append((f"R{len(queue) + 1}", child))
            seen.add(doi)
            print(n + 1, len(queue), len(seen), flush=True)
    (here / "edges.json").write_text(json.dumps(graph, indent=1) + "\n")


if __name__ == "__main__":
    explore()
