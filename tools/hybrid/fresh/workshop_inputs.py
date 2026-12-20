"""F17. В просмотрщик направляются только раздельные входы F3/F5."""
import hashlib
import json

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.hip import NAMES, RISE
from tools.hybrid.fresh.volume import VIEW

SOURCES={
    'skr':('Vitsippan 1:1','SKR · Willers Arkitekter AB',
           'https://skr.se/byggandeochbostaderplanering/exempelritningarforbygglov.9178.html'),
    'kit':('FZK Haus','Institute for Automation and Applied Informatics (IAI) / KIT',
           'https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples'),
    **{f'lev{i}':(NAMES[i],'Jiri Lev, architect',f'https://lev.au/go/tasmanian-house-{i}')
       for i in (2,3)},
}


def export(path,target):
    data=path.read_bytes()
    for r in json.loads(data):
        if set(r)!=set('side level pitch edge peak length doors windows'.split()):
            raise ValueError('Неизвестный вход')
        if path.stem==vocab.BLIND and r['windows']:
            raise ValueError('Заданы окна')
        for gap in r['windows']:
            if set(gap)!={'offset','width'}:
                raise ValueError('Скрытые данные окна')
        for door in r['doors']:
            if set(door)!={'offset','width','role'}:
                raise ValueError('Скрытые данные двери')
    target.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def main():
    directory=VIEW/'workshop'
    directory.mkdir(exist_ok=True,parents=True)
    records={}
    for key,(title,author,url) in SOURCES.items():
        lev=key.startswith('lev')
        path=(DATA.parent/'lev/cases' if lev else DATA)/key
        inputs={m:export(path/f'{m}.json',directory/f'{key}-{m}.json') for m in ['blind','given']}
        rise=RISE[int(key[-1])] if lev else 0
        records[key]=dict(title=title,author=author,url=url,hash=inputs,hip=rise)
    (directory/'projects.json').write_text(json.dumps(records,indent=2,ensure_ascii=False)+'\n')
    print(directory,len(records))


if __name__=='__main__':
    main()
