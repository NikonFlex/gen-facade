"""F31. Продолжить проверенный F27 в новом каталоге без повторного обучения."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from tools.hybrid.fresh import candidates, glb_assets, measured_gallery
from tools.hybrid.fresh import reproduce as r

VALIDATOR = 'export/gltf-validator-2.0.0-dev.3.10.tgz'


def verify(base, hashes):
    prior = json.loads((base/'check.json').read_text())
    if (hashes != prior['expected'] or hashes != prior['actual'] or prior['mismatch']
            or any(prior['changed'].values()) or r.compare(base, hashes)):
        raise ValueError('Нужны воспроизведённые результаты F27')


def inherited():
    catalog = json.loads((r.DOC/'gallery-check.json').read_text())
    wanted = measured_gallery.LIBRARY.split() + ['lev.json', 'GLTFExporter.js', 'TextureUtils.js']
    result = {str(r.ROOT/'viewer'/name): catalog[name] for name in wanted}
    result[str(r.DOC/'passports.json')] = r.digest(r.DOC/'passports.json')
    register = candidates.passports()
    for key in ('lev2', 'lev3'):
        result[str(r.ROOT/'passports'/(key+'.json'))] = register[key]['version']
    return result


def sources():
    docs = candidates.documents()
    inputs = {k: v for group in docs.values() for k, v in group.items()}
    inputs[VALIDATOR] = r.digest(r.ROOT/VALIDATOR)
    names = r.CONFIG['registries'].split() + r.CONFIG['extra_registries'].split()
    return {str(r.ROOT): inputs, str(r.DOC): r.fingerprints(r.DOC, names),
            str(r.CODE): r.code_sources()}


def prepare(base, dest):
    verify(base, r.expected_files() | r.extras())
    inputs = sources()
    for folder, hashes in inputs.items():
        r.stage(Path(folder), dest/folder, hashes)
    borrowed = inherited()
    r.copy_verified(base, dest, borrowed)
    (dest/'logs').mkdir()
    root = dest/r.ROOT
    glb_assets.validator(root/VALIDATOR, root/'export/node_modules/gltf-validator')
    return inputs, borrowed


async def main(base):
    dest = Path(tempfile.mkdtemp(prefix='supplement-', dir=r.ROOT))
    print(dest, flush=True)
    inputs, borrowed = prepare(base, dest)
    reports = r.CONFIG['extra_reports'].split()
    expected = r.fingerprints(Path('.'), [str(r.DOC/name) for name in reports])
    info = await r.versions(dest)
    await r.branch(dest, 'supplement')
    changed = {k: r.compare(dest/k, values) for k, values in inputs.items()}
    changed['inherited'] = r.compare(dest, borrowed)
    bad = r.compare(dest, expected)
    actual = r.fingerprints(dest, [k for k in expected if (dest/k).is_file()])
    result = dict(baseline=r.digest(base/'check.json'), inputs=inputs, inherited=borrowed,
                  changed=changed, mismatch=bad, environment=info, expected=expected, actual=actual)
    (dest/'check.json').write_text(json.dumps(result, indent=2)+'\n')
    print(len(expected), 'reports', bad, changed)
    if bad or any(changed.values()):
        raise ValueError('Есть расхождения')


if __name__ == '__main__':
    asyncio.run(main(Path(sys.argv[1])))
