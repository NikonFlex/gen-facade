"""F14. Независимые процедурные задачи на отметки. Метры от пола текущего этажа."""
import hashlib
import json
import random
from pathlib import Path

import numpy

ROOT = Path('tmp/hybrid/fresh/apertures')
SEEDS = dict(train=783140, validation=783141, shift=783142)
SIZES = dict(train=8192, validation=512, shift=512)
COLUMNS = ['row','level','pitch','length','center','width']


def regime(rng):
    # Режимы охватывают как низкие подоконники, так и высокие полосы.
    sill = rng.uniform(.25,1.15)
    head = rng.uniform(max(1.95,sill+1.),2.55)
    return sill, head, rng.choice([.95,1.25,1.55,1.85]), rng.choice([0.,.12,.28])


def spans(rng, length):
    n = max(1,round(length/rng.uniform(2.4,4.7)))
    step = (length-.6)/n
    for i in range(n):
        center = .3 + (i+.5)*step + rng.uniform(-.08,.08)*step
        yield center, min(.76*step,2.4)


def sample(rng, pitch, length, style):
    sill, head, width, variety = style
    move = rng.uniform(-variety,variety)
    for x, limit in spans(rng, length):
        w = min(width*rng.choice([.8,1.,1.,1.,1.2]),limit)
        bottom = sill + move + variety*(width-w)
        top = head + move
        # Редкие узкие верхние окна либо низкие крупные блоки.
        if rng.random()<variety:
            if rng.random()<.5:
                bottom, w = top-rng.uniform(.55,.9), min(w,.95)
            else:
                bottom, w = .08, min(limit,1.65*w)
        yield x,w,max(.05,bottom),min(pitch-.12,top)


def training(rng):
    width,depth = rng.uniform(8.,16.),rng.uniform(6.,12.)
    pitch = rng.uniform(2.7,3.4)
    style = regime(rng)
    for row in range(rng.choice([4,8])):
        level = row//4
        length = depth if row%2 else width
        if row%4 and rng.random()<.14:
            continue
        for x,w,low,high in sample(rng,pitch,length,style):
            yield [row,level,pitch,length,x,w], [low,high]


# Другой механизм. Модульная сетка, чередование каталогов этажей или сторон,
# одинаковая ширина бывает у высоких и у низких проёмов.
CATALOG = (((1.,.35,2.4),(1.4,.35,2.4),(1.,1.35,2.4)),
           ((1.,.8,2.),(1.4,.8,2.),(1.8,.8,2.)),
           ((1.8,1.2,2.25),(1.4,1.2,2.25),(1.,.2,2.25)),
           ((1.,.65,2.3),(1.4,.65,2.3),(1.8,.65,2.3)))


def shifted(rng):
    pitch = rng.choice([2.65,2.85,3.05,3.25])
    half = rng.choice([True,False])
    types = rng.sample(CATALOG,2)
    counts = rng.randint(3,5),rng.randint(2,4)
    steps = rng.choice([2.6,3.,3.4]),rng.choice([2.8,3.2,3.6])
    for row in range(8):
        if row%4==3 and rng.random()<.4:
            continue
        choices = types[row//4 if half else row%2]
        n,step = counts[row%2],steps[row%2]
        shift = rng.choice([-.1,0.,.1])
        for i in range(n):
            if rng.random()<.2 and i>0:
                continue
            w,low,high = rng.choice(choices)
            yield [row,row//4,pitch,n*step,(i+.5)*step+shift,w],[low,high]


def validate(x,y):
    if (len(x)<2 or len(x)!=len(y) or not numpy.isfinite(x).all() or not numpy.isfinite(y).all()
            or numpy.any(y[:,0]<0) or numpy.any(y[:,1]<=y[:,0]) or numpy.any(y[:,1]>x[:,2])):
        raise ValueError('Неверные отметки')
    ends = {}
    for row,level,_pitch,length,center,w in sorted(x.tolist()):
        if (row not in range(8) or level!=row//4 or w<=0 or center-w/2<ends.get(row,.25)
                or center+w/2>length-.25):
            raise ValueError('Оси или пересечение проёмов')
        ends[row] = center+w/2
    return True


def generate(source,index):
    rng = random.Random((SEEDS[source]<<32)+index)  # noqa: S311 — воспроизводимая синтетика
    recipe = shifted if source=='shift' else training
    x,y = (numpy.array(v,dtype='float32') for v in zip(*recipe(rng),strict=True))
    validate(x,y)
    return x,y


def pad(houses):
    n = max(len(x) for x,_ in houses)
    x = numpy.zeros((len(houses),n,len(COLUMNS)),dtype=numpy.float32)
    y = numpy.zeros((len(houses),n,2),dtype=numpy.float32)
    valid = numpy.zeros((len(houses),n),dtype=bool)
    for i,(a,b) in enumerate(houses):
        x[i,:len(a)] = a
        y[i,:len(b)] = b
        valid[i,:len(a)] = True
    return dict(x=x,y=y,valid=valid)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root,sizes):
    root.mkdir(exist_ok=True,parents=True)
    records,seen = {},set()
    for source,count in sizes.items():
        houses=[generate(source,i) for i in range(count)]
        for x,_ in houses:
            key = numpy.round(x*1000).astype('int32').tobytes()
            if key in seen:
                raise ValueError('Повтор плана')
            seen.add(key)
        arrays = pad(houses)
        path = root/f'{source}.npz'
        numpy.savez_compressed(path,**arrays)
        records[source] = dict(seed=SEEDS[source], houses=count, windows=int(arrays['valid'].sum()),
                               sha256=sha(path))
    return records


if __name__ == '__main__':
    data = build(ROOT,SIZES)
    print(data)
    manifest = dict(generator=sha(Path(__file__)),columns=COLUMNS, splits=data)
    (ROOT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
