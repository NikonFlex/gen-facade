"""F31. Продолжить проверенный F27 в новом каталоге без повторного обучения."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from tools.hybrid.fresh import candidates, glb_assets, measured_gallery, reproduce

VALIDATOR = 'export/gltf-validator-2.0.0-dev.3.10.tgz'


def verify(base, hashes):
    prior = json.loads((base/'check.json').read_text())
    if (hashes != prior['expected'] or hashes != prior['actual'] or prior['mismatch']
            or any(prior['changed'].values()) or reproduce.compare(base, hashes)):
        raise ValueError('Нужны воспроизведённые результаты F27')


def inherited():
    catalog = json.loads((reproduce.DOC/'gallery-check.json').read_text())
    wanted = measured_gallery.LIBRARY.split() + ['lev.json', 'GLTFExporter.js', 'TextureUtils.js']
    result = {str(reproduce.ROOT/'viewer'/name): catalog[name] for name in wanted}
    result[str(reproduce.DOC/'passports.json')] = reproduce.digest(reproduce.DOC/'passports.json')
    register = candidates.passports()
    for key in ('lev2', 'lev3'):
        result[str(reproduce.ROOT/'passports'/(key+'.json'))] = register[key]['version']
    return result


def sources():
    docs = candidates.documents()
    inputs = {k: v for group in docs.values() for k, v in group.items()}
    inputs[VALIDATOR] = glb_assets.VALIDATOR_PIN
    names = reproduce.CONFIG['registries'].split() + reproduce.CONFIG['extra_registries'].split()
    return {
        str(reproduce.ROOT): inputs,
        str(reproduce.DOC): reproduce.fingerprints(reproduce.DOC, names),
        str(reproduce.CODE): reproduce.code_sources(),
    }


def prepare(base, dest):
    verify(base, reproduce.expected_files() | reproduce.extras())
    inputs = sources()
    for folder, hashes in inputs.items():
        reproduce.stage(Path(folder), dest/folder, hashes)
    borrowed = inherited()
    reproduce.copy_verified(base, dest, borrowed)
    (dest/'logs').mkdir()
    root = dest/reproduce.ROOT
    glb_assets.validator(root/VALIDATOR, root/'export/node_modules/gltf-validator')
    return inputs, borrowed


async def main(base):
    dest = Path(tempfile.mkdtemp(prefix='supplement-', dir=reproduce.ROOT))
    print(dest, flush=True)
    inputs, borrowed = prepare(base, dest)
    reports = reproduce.CONFIG['extra_reports'].split()
    expected = reproduce.fingerprints(Path('.'), [str(reproduce.DOC/name) for name in reports])
    info = await reproduce.versions(dest)
    await reproduce.branch(dest, 'supplement')
    changed = {k: reproduce.compare(dest/k, values) for k, values in inputs.items()}
    changed['inherited'] = reproduce.compare(dest, borrowed)
    bad = reproduce.compare(dest, expected)
    actual = reproduce.fingerprints(dest, [k for k in expected if (dest/k).is_file()])
    result = dict(baseline=reproduce.digest(base/'check.json'), inputs=inputs, inherited=borrowed,
                  changed=changed, mismatch=bad, environment=info, expected=expected, actual=actual)
    reproduce.finish(dest, result)


if __name__ == '__main__':
    asyncio.run(main(Path(sys.argv[1])))
