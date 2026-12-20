"""Опись непрерывного блока каталога NDSU. Версии сохраняются отдельными строками."""
import csv
import hashlib
import html
import re
from collections import Counter

from tools.hybrid.fresh.extract import ROOT

BLOCK = range(7120, 7200)


def plain(source):
    return ' '.join(html.unescape(re.sub('<[^>]+>', '', source)).split())


def catalogue(source):
    for index, row in enumerate(re.findall('<tr[^>]*>(.*?)</tr>', source, re.I | re.S), 1):
        cells = re.findall('<td[^>]*>(.*?)</td>', row, re.I | re.S)
        if len(cells) < 2:
            continue
        label = plain(cells[1])
        match = re.match(r'(\d{4})(?!\d)', label)
        if not match or int(match[1]) not in BLOCK:
            continue
        links = re.findall(r'href="([^"]+)"', cells[1])
        links = [u.replace('http://www.ag.ndsu.edu/', 'https://www.ag.ndsu.edu/') for u in links]
        yield dict(row=index, family=match[1], label=label, year=plain(cells[2]),
                   sheets=plain(cells[3]), url='|'.join(links), usage='review_only')


def main():
    source = (ROOT / 'housing.html').read_bytes()
    records = list(catalogue(source.decode()))
    urls = Counter(r['url'] for r in records)
    for r in records:
        r['duplicate_link'] = int(urls[r['url']] > 1)
    with (ROOT / 'housing.tsv').open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0].keys(), delimiter='\t',
                                lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    print(hashlib.sha256(source).hexdigest())
    print(len(records), 'rows', len({r['family'] for r in records}), 'codes')
    print({k: v for k, v in urls.items() if v > 1})


if __name__ == '__main__':
    main()
