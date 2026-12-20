"""Подготовить локальные модули Three r160 без запросов из браузера на внешние сайты."""
import hashlib
import tarfile
from pathlib import Path

ROOT = Path('tmp/hybrid/fresh')
PIN = '1ee2f935c4f555814b388e87b5ef78a44856bd2e9d0feb88643a6e193fb42856'


def prepare(package, viewer):
    if hashlib.sha256(package.read_bytes()).hexdigest() != PIN:
        raise ValueError('Нужен npm pack three@0.160.0')
    with tarfile.open(package, 'r:gz') as archive:
        def file(name):
            return archive.extractfile('package/'+name).read()

        for src, name in [('build/three.module.js', 'three.module.js'),
                          ('LICENSE', 'three-license.txt')]:
            if not (viewer/name).exists():
                (viewer/name).write_bytes(file(src))
            elif (viewer/name).read_bytes() != file(src):
                raise ValueError('Three.js или лицензия отличаются от исходной версии')
        for src in ('utils/TextureUtils.js', 'exporters/GLTFExporter.js',
                    'utils/BufferGeometryUtils.js', 'loaders/GLTFLoader.js'):
            code = file('examples/jsm/'+src)
            code = code.replace(b"from 'three'", b"from './three.module.js'")
            code = code.replace(b"'./../utils/TextureUtils.js'", b"'./TextureUtils.js'")
            code = code.replace(b"'../utils/BufferGeometryUtils.js'", b"'./BufferGeometryUtils.js'")
            banner = b'// Three.js r160 MIT, see three-license.txt\n'
            (viewer/Path(src).name).write_bytes(banner+code)


VALIDATOR_PIN = '4e03dbdc3bc0d1342afd5d2d7ae341a7e3474502ccb872b02dbbaddaee0fdec6'


def validator(package, dest):
    if hashlib.sha256(package.read_bytes()).hexdigest() != VALIDATOR_PIN:
        raise ValueError('Нужен npm pack gltf-validator@2.0.0-dev.3.10')
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(package, 'r:gz') as archive:
        for name in ('LICENSE', 'NOTICES', 'package.json', 'index.js', 'gltf_validator.dart.js'):
            (dest/name).write_bytes(archive.extractfile('package/'+name).read())


if __name__ == '__main__':
    prepare(ROOT/'export/three-0.160.0.tgz', ROOT/'viewer')
