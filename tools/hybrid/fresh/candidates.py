"""F28. Учёт первичных комплектов, связанных редакций и оснований для просмотра."""
import csv
import json
from collections import Counter
from pathlib import Path

from tools.hybrid.fresh import framing, kit, lev, vocab
from tools.hybrid.fresh.reproduce import DOC, ROOT, compare

RELATED = [
    {'skr', 'skr-wing'}, {'lev2', 'lev3'}, {'ARK1A', 'ARK3A'},
    {'house1', 'house2', 'house5', 'house6'}, {'th8x8', 'th8x16', 'th8x20'},
]
VOCAB = dict(route='next probe hold outside', design='discuss split unclear unrated',
             documents='bounded partial conflict complex', use='view research noncommercial')


def read(name):
    with (DOC/(name+'.tsv')).open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def passports():
    return json.loads((DOC/'passports.json').read_text())['projects']


def references():
    """IFC для сверки редакций FreeCAD не считаем самостоятельными проектами."""
    for r in read('field-viewer'):
        yield r['id'], 'ifc/'+r['id']+'.ifc', r
    for r in read('skr-site'):
        key = r['key']
        folder = 'skr/' if key in (vocab.PLAN, 'facades', 'section') else 'skr/site/'
        yield 'skr-wing' if key.startswith('add-') else 'skr', folder+key+'.pdf', r
    for r in read('freecad-files'):
        if r['local'].endswith('.pdf'):
            yield Path(r['local']).stem, 'osarch/'+r['local'], r
    for r in read('opening-design'):
        if r['sha256'] != '-':
            yield r['id'], 'od/'+r['id']+'.ifc', r
    for r in read('opening-supplement'):
        yield r['project'], 'od/page2/'+r['local'], r
    yield from historical()


def historical():
    for r in read('csic'):
        yield r['id'], 'csic/'+r['id']+'.pdf', r
    for r in read('helsinki'):
        yield r['document'].split('-')[0], 'helsinki/'+r['document']+'.pdf', r
    for r in read('habs'):
        ext = 'tif' if r['url'].endswith('.tif') else 'jpg'
        yield r['set'], 'habs/'+r['set'][:2]+r['sheet'].zfill(2)+'.'+ext, r


def documents():
    book = 'e1ae04f00addc40aefc9713ac1f1b86dcb5e72d8e0cd86faad1d313457e0e83a'
    if book not in (DOC/'quality.md').read_text():
        raise ValueError('Проверить буклет')
    docs = {'kit': {'sources/KIT-FZK.ifc': kit.SHA}, 'Baccarat': {'studiolada/book.pdf': book}}
    for n, sha in lev.SHA.items():
        docs[f'lev{n}'] = {f'lev/house{n}.pdf': sha}
    for n, sha in framing.DIGEST.items():
        docs[f'th8x{n}'] = {f'sources/th8x{n}.pdf': sha}
    for project, filename, row in references():
        items = docs.setdefault(project, {})
        if filename in items:
            raise ValueError(filename)
        items[filename] = row['sha256']
    return docs


def verify_files(docs, root):
    for project, files in docs.items():
        if bad := compare(root, files):
            raise ValueError((project, bad))


def bind(registered, docs):
    if set(registered) != {'lev2', 'lev3', 'kit', 'skr'}:
        raise ValueError('Изменился состав паспортов')
    for key, entry in registered.items():
        if entry['train'] is not False or entry['scope'] != 'technical_only':
            raise ValueError('Изменилось назначение паспорта')
        expected = docs[key]
        if key == 'skr':
            expected = {Path(p).stem: v for p, v in expected.items()
                        if not p.startswith('skr/site/')}
        else:
            one, = expected.values()
            expected = {'ifc' if key == 'kit' else 'pdf': one}
        if expected != entry['sha256']:
            raise ValueError(key)


def check_row(r, registered):
    key = r['id']
    if not all(r[k].strip() for k in ('family', 'source', 'title', 'note')):
        raise ValueError(key)
    if any(r[k] not in choices.split() for k, choices in VOCAB.items()):
        raise ValueError(key)
    if key in registered and r['family'] != registered[key]['family']:
        raise ValueError(key)
    if r['route'] == 'next' and (key not in registered or not registered[key]['screen']
                                 or r['design'] != 'discuss' or r['documents'] != 'bounded'
                                 or r['use'] != 'research'):
        raise ValueError(key)


def validate(rows, docs, registered):
    fields = {'id', 'basis', 'family', 'source', 'title', 'note', *VOCAB}
    if not all(set(r) == fields and r['basis'] == 'desk' for r in rows):
        raise ValueError('Только предварительные карточки без допусков и голосов людей')
    hashes = [v for files in docs.values() for v in files.values()]
    if len(set(hashes)) != len(hashes):
        raise ValueError('Один документ использован повторно')
    by_id = {r['id']: r for r in rows}
    if set(by_id) != set(docs) or len(by_id) != len(rows):
        raise ValueError('Не все комплекты учтены ровно один раз')
    for row in rows:
        check_row(row, registered)
    for group in RELATED:
        if len({(by_id[k]['family'], by_id[k]['source']) for k in group}) != 1:
            raise ValueError('Родственные версии разнесены')
    for family in {r['family'] for r in rows}:
        if len({r['source'] for r in rows if r['family'] == family}) != 1:
            raise ValueError(family)


def audit(rows):
    docs, registered = documents(), passports()
    bind(registered, docs)
    validate(rows, docs, registered)
    names = {r['source'] for r in rows}
    next_rows = [r for r in rows if r['route'] == 'next']
    report = dict(sets=len(rows), files=sum(map(len, docs.values())), sources=len(names),
                  families=len({r['family'] for r in rows}), passports=sorted(registered),
                  basis='desk', by_source={},
                  next=sorted(r['id'] for r in next_rows),
                  next_families=sorted({r['family'] for r in next_rows}))
    for key in VOCAB:
        report[key+'s' if key == 'route' else key] = Counter(r[key] for r in rows)
    for name in sorted(names):
        group = [r for r in rows if r['source'] == name]
        report['by_source'][name] = dict(
            sets=len(group), families=len({r['family'] for r in group}),
            routes=Counter(r['route'] for r in group))
    return report


if __name__ == '__main__':
    rows = read('candidate-ledger')
    result = audit(rows)
    verify_files(documents(), ROOT)
    text = json.dumps(result, indent=2, ensure_ascii=False)+'\n'
    (DOC/'candidate-counts.json').write_text(text)
    print(text)
