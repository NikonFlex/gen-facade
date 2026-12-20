"""Offline accounting of searches. Run from anywhere. No requests, no imports from the project."""

import csv
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).parent


def read(name, quoted=False):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t", quoting=0 if quoted else csv.QUOTE_NONE))


def require(valid, label):
    if not valid:
        raise ValueError(f"Invalid record or count in {label}")


def canonical(url):
    parsed = urlsplit(url)
    require(parsed.scheme in {"http", "https"} and parsed.hostname, url)
    host = parsed.hostname.lower().removeprefix("www.")
    preprint = re.fullmatch(r"/(?:abs|pdf|html)/([0-9]+\.[0-9]+)(?:v\d+)?(?:\.pdf)?/?", parsed.path)
    if host == "arxiv.org" and preprint:
        return "arxiv:" + preprint[1]
    if host in {"doi.org", "dx.doi.org"}:
        return "doi:" + parsed.path.lower().strip("/")
    return host, parsed.port, parsed.path.rstrip("/"), parsed.query


def search(wave):
    rows = read("search/" + wave + ".tsv")
    hits = {r["key"] + "." + r["rank"]: r for r in rows}
    require(len(rows) == len(hits), wave)
    queries = {}
    for r in rows:
        key, query = r["key"], " ".join(r["query"].casefold().split())
        require(key.startswith(wave) and query and queries.setdefault(key, query) == query, key)
        require((r["rank"] == "0") == (r["url"] == ""), key)
        require(None not in r and r["url"] is not None, key)
    empty = {k for k in queries if k + ".0" in hits}
    require(all((k + ".1" in hits) == (k not in empty) for k in queries), wave)
    print(wave, len(queries), len(queries) - len(empty), len(rows) - len(empty))
    return hits, queries


def survey():
    print("wave queries with_URL URL_rows")
    hits, queries = {}, {}
    for wave in "ABCDEFGH":
        rows, phrases = search(wave)
        hits.update(rows)
        queries.update(phrases)
    urls = [r["url"] for r in hits.values() if r["url"]]
    success = {v for k, v in queries.items() if k + ".1" in hits}
    print("unique_queries", len(set(queries.values())), "with_URL", len(success))
    print(
        "rows_URL",
        len(urls),
        "exact_URL",
        len(set(urls)),
        "normalized",
        len(set(map(canonical, urls))),
    )
    print("no_URL", " ".join(k for k in queries if k + ".0" in hits))
    families = Counter(r["family"] for r in hits.values() if r["rank"] in {"1", "0"})
    print("families", dict(sorted(families.items())))
    prior = {" ".join(r["query"].casefold().split()) for r in read("web.tsv")}
    print("prior_web", len(prior), "new_with_URL_vs_prior_web", len(success - prior))
    require(len(success - prior) >= 500, "500 searches")
    return hits


def records(hits):
    works = read("citations.tsv", True)
    screen = read("screen.tsv")
    require([r["key"] for r in screen] == [r["key"] for r in works], "screen.tsv")
    print("screen", len(screen), "repositories", len(read("repositories.tsv")))
    edges = json.loads((HERE / "edges.json").read_text())
    require(set(edges) == {r["doi"] for r in works if r["status"] == "ok"}, "edges.json")
    crossref = read("crossref.tsv", True)
    print(
        "crossref_queries",
        len({r["key"] for r in crossref}),
        "rows",
        len(crossref),
        "distinct_DOI",
        len({r["DOI"] for r in crossref}),
    )
    print(
        "crossref_records",
        len(works),
        "ref_lists",
        sum(bool(v) for v in edges.values()),
        "edges",
        sum(map(len, edges.values())),
        "target_DOI",
        len(set().union(*edges.values())),
    )
    archive = read("arxiv.tsv")
    require(len(archive) == len({r["id"] for r in archive}), "arxiv ID")
    require(all(r["id"] in hits[r["hit"]]["url"] for r in archive), "arxiv URL")
    print(
        "arxiv",
        len(archive),
        "abstract_available",
        sum(r["abstract_available"] == "yes" for r in archive),
    )
    verify_tables(hits)


def verify_tables(hits):
    for name in ("cards", "criteria"):
        rows = read(name + ".tsv")
        require(all(None not in row and all(row.values()) for row in rows), name)
        print(name, len(rows))
        if name == "cards":
            require(len({r["hit"] for r in rows}) == len(rows), name)
            require(all(hits[r["hit"]]["url"] == r["url"] for r in rows), name)
            print("by_basis", dict(Counter(r["basis"] for r in rows)))
        else:
            print("roles", dict(Counter(r["role"] for r in rows)))
            require([int(r["id"]) for r in rows] == list(range(1, 86)), name)


if __name__ == "__main__":
    records(survey())
