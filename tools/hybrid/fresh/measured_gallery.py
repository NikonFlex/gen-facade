"""F31. Состав отдельного просмотра двух проектов и эскиза."""
import json
import shutil

from tools.hybrid.fresh.reproduce import CODE, DOC, ROOT, fingerprints

GENERATED = {'lev2.glb', 'lev3.glb'}
LIBRARY = 'GLTFLoader.js BufferGeometryUtils.js three.module.js three-license.txt cottage.glb'


def assets():
    src = {k: ROOT/'viewer'/k for k in LIBRARY.split()}
    for name in ('contours.mjs', 'measured.css', 'measured_ui.mjs'):
        src[name] = CODE/name
    src['index.html'] = CODE/'measured.html'
    src['facade-check.json'] = DOC/'facade-check.json'
    return src


def files():
    return GENERATED | set(assets())


def check(folder, partial=False):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Ожидался каталог просмотра')
    found = set()
    for entry in folder.iterdir():
        if entry.is_symlink() or not entry.is_file():
            raise ValueError(entry.name)
        found.add(entry.name)
    needed = GENERATED if partial else files()
    if errors := (found - files()) | (needed - found):
        raise ValueError(sorted(errors))


def main():
    folder = ROOT/'measured'
    check(folder, partial=True)
    for name, path in assets().items():
        shutil.copyfile(path, folder/name)
    check(folder)
    hashes = fingerprints(folder, files())
    (DOC/'measured-gallery.json').write_text(json.dumps(hashes, indent=2)+'\n')
    print(len(hashes), 'files')


if __name__ == '__main__':
    main()
