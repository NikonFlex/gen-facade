"""F27. Явный состав демонстрации. Ответы открыты, это не колода для эксперимента."""
import json
import shutil

from tools.hybrid.fresh import glb_assets
from tools.hybrid.fresh.reproduce import CODE, DOC, ROOT, digest

VIEW = ROOT / 'viewer'
STATIC = """
assignment.mjs bim.js compare.html compare.js cottage-trace.json drawing.mjs edit_steps.mjs
elevation.js evidence.js formats.html formats.js glb.mjs grouping.css grouping.html grouping.mjs
index.html module.html module_grid.mjs module_scene.mjs module_ui.mjs pair_views.mjs pairs.html
pairs.js panel.mjs paper.mjs questions.html questions.js roof.js screening.html screening.js
steps.html steps.mjs study.css study.html study.mjs trace.css trace.html trace.mjs trace_ui.mjs
view.js wing.html wing.js workshop.css workshop.html workshop.mjs workshop_file.mjs
workshop_scene.mjs workshop_ui.mjs
"""
GENERATED = """
E.png N.png S.png W.png compare.json demo.json documents.json edit-steps.json
entry-4-0.json entry-4-1.json entry-5-0.json entry-5-1.json entry-6-0.json entry-6-1.json
entry-7-0.json entry-7-1.json formats.json grouping.json kit.json learning.json lev.json
pair-files.json pairs.json questions.json screening.json section.png shortlist.json skr.json
tiny.json wing.json workshop/kit-blind.json workshop/kit-given.json workshop/lev2-blind.json
workshop/lev2-given.json workshop/lev3-blind.json workshop/lev3-given.json workshop/projects.json
workshop/skr-blind.json workshop/skr-given.json
"""
ASSETS = """
BufferGeometryUtils.js GLTFExporter.js GLTFLoader.js TextureUtils.js three-license.txt
three.module.js cottage.glb ramirans.jpg ramirans.json trace.png
"""


def viewer_files():
    return set(STATIC.split() + GENERATED.split() + ASSETS.split())


def check(path, partial=False):
    if path.is_symlink() or not path.is_dir():
        raise ValueError('Ожидался каталог галереи')
    found = set()
    for entry in path.rglob('*'):
        key = entry.relative_to(path).as_posix()
        if entry.is_symlink() or (not entry.is_file() and key != 'workshop'):
            raise ValueError(key)
        if entry.is_file():
            found.add(key)
    expected = viewer_files()
    required = set(GENERATED.split()) if partial else expected
    if missing := (found - expected) | (required - found):
        raise ValueError(sorted(missing))


def illustrations():
    import pymupdf

    from tools.hybrid.fresh.lev import SHA

    plan = ROOT/'lev/house3.pdf'
    paper = ROOT/'csic/6118.pdf'
    data = json.loads((DOC/'ramirans.json').read_text())
    if digest(plan) != SHA[3] or digest(paper) != data['source']['sha256']:
        raise ValueError('Изменились листы')
    with pymupdf.open(plan) as doc:
        area = pymupdf.Rect(360, 204, 814, 560)
        pix = doc[2].get_pixmap(matrix=pymupdf.Matrix(2.5, 2.5), clip=area)
        pix.save(str(ROOT/'lev/trace.png'))
    shutil.copyfile(ROOT/'lev/trace.png', VIEW/'trace.png')
    with pymupdf.open(paper) as doc:
        item, = (x for x in doc[7].get_images() if x[2:4] == (1464, 715))
        (VIEW/'ramirans.jpg').write_bytes(doc.extract_image(item[0])['image'])
    if digest(VIEW/'ramirans.jpg') != data['jpeg']:
        raise ValueError('Изменилась схема Ramiráns')
    shutil.copyfile(DOC/'ramirans.json', VIEW/'ramirans.json')


def main():
    check(VIEW, partial=True)
    base = ROOT/'export'
    glb_assets.prepare(base/'three-0.160.0.tgz', VIEW)
    glb_assets.validator(base/'gltf-validator-2.0.0-dev.3.10.tgz',
                         base/'node_modules/gltf-validator')
    illustrations()
    for name in STATIC.split():
        shutil.copyfile(CODE/name, VIEW/name)


if __name__ == '__main__':
    main()
