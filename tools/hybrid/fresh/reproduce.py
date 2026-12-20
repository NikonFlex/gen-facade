"""F19. Изолированная пересборка из кэша оригиналов. Без скачиваний и публикации."""
import asyncio
import hashlib
import json
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path('tmp/hybrid/fresh')
DOC = Path('docs/hybrid')
CODE = Path('tools/hybrid/fresh')
CONFIG = tomllib.loads(Path(__file__).with_suffix('.toml').read_text())
GEOMETRY = (ROOT / 'venv/bin/python').absolute()
NODE = shutil.which('node')


def local(base, name):
    path = base / name
    if Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError(f'Некорректное имя {name}')
    if not path.resolve().is_relative_to(base.resolve()):
        raise ValueError(f'Путь вне директории {name}')
    return path


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprints(base, names):
    return {name: digest(local(base, name)) for name in sorted(names)}


def stage(base, dest, expected):
    dest.mkdir(parents=True, exist_ok=False)
    copy_verified(base, dest, expected)


def copy_verified(base, dest, expected):
    for name, sha in expected.items():
        path = local(dest, name)
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local(base, name), path)
        if digest(path) != sha:
            raise ValueError(f'Изменился исходник {name}')


def compare(dest, expected):
    bad = []
    for key, sha in expected.items():
        path = local(dest, key)
        if not path.is_file() or digest(path) != sha:
            bad.append(key)
    return bad


def code_sources():
    included = {'.py', '.toml', '.mjs', '.html', '.js', '.css'}
    code = [p.name for p in CODE.iterdir() if p.suffix in included]
    code.append('cottage-trace.json')
    return fingerprints(CODE, code)


def sources():
    assets = CONFIG['originals'].split() + CONFIG['packages'].split()
    return {str(ROOT): fingerprints(ROOT, assets),
            str(DOC): fingerprints(DOC, CONFIG['registries'].split()),
            str(CODE): code_sources()}


def expected_files():
    report = fingerprints(DOC, CONFIG['direct'].split())
    items = {str(DOC/k): v for k, v in report.items()}
    for key, name in CONFIG['produced'].items():
        items[str(ROOT/name)] = digest(DOC/key)
    return items


def extras():
    return json.loads((DOC / 'replay-fixtures.json').read_text())


def environment(dest):
    return dict(HOME=str(dest), PYTHONPATH='.', PYTHONDONTWRITEBYTECODE='1',
                PYTHONNOUSERSITE='1', LANG='C.UTF-8', PATH='/usr/bin:/bin')


async def runtime(dest, exe):
    proc = await asyncio.create_subprocess_exec(
        exe, '-m', 'tools.hybrid.fresh.runtime_info', env=environment(dest), cwd=dest,
        stdout=asyncio.subprocess.PIPE)
    out, _ = await proc.communicate()
    if proc.returncode:
        raise RuntimeError('Не удалось определить версии')
    return json.loads(out)


async def versions(dest):
    node = await asyncio.create_subprocess_exec(
        NODE, '--version', env=environment(dest), cwd=dest, stdout=asyncio.subprocess.PIPE)
    out, _ = await node.communicate()
    if node.returncode:
        raise RuntimeError('Не удалось определить версию Node')
    return dict(node=out.decode().strip(), node_binary=digest(Path(NODE)),
                main=await runtime(dest, sys.executable), geometry=await runtime(dest, GEOMETRY))


def invocation(name):
    if name in ('workshop_trials', 'workshop_geometry', 'edit_replay', 'edit_demo',
                'trace_audit', 'glb_check', 'measured_export'):
        return [NODE, str(CODE / (name+'.mjs'))]
    if name in ('lev_generate', 'lev_measure'):
        module = name.removeprefix('lev_')
        return [sys.executable, '-c', f'from tools.hybrid.fresh.{module} import main, DATA; '
                'main(DATA.parent / "lev/cases")']
    geo = name in CONFIG['models'].split() or name in CONFIG['geometry'].split()
    return [str(GEOMETRY) if geo else sys.executable, '-m', 'tools.hybrid.fresh.'+name]


async def step(dest, name):
    if not name.isidentifier():
        raise ValueError(name)
    log = dest/'logs'/(name+'.log')
    output = CONFIG['stdout'].get(name)
    target = dest/ROOT/output if output else log
    with log.with_suffix('.err').open('wb') as err, target.open('wb') as out:
        env = environment(dest)
        process = await asyncio.create_subprocess_exec(
            *invocation(name), cwd=dest, stdout=out, stderr=err, env=env)
        if await process.wait():
            raise RuntimeError(f'{name} failed, see {err.name}')


async def branch(dest, key):
    for name in CONFIG[key].split():
        print(key, name, flush=True)
        await step(dest, name)
        (dest/'logs'/(name+'.ok')).touch()


def prepare(dest):
    if not GEOMETRY.is_file() or not NODE:
        raise ValueError('Нужны venv для геометрии и node')
    inputs = sources()
    for folder, hashes in inputs.items():
        stage(Path(folder), dest/folder, hashes)
    (dest / ROOT / 'viewer').mkdir()
    (dest / 'logs').mkdir()
    return inputs


async def main():
    dest = Path(tempfile.mkdtemp(prefix='repeat-', dir=ROOT))
    print(dest, flush=True)
    inputs = prepare(dest)
    expected = expected_files() | extras()
    info = await versions(dest)
    for key in ('main', 'models', 'transfer', 'finish'):
        await branch(dest, key)
    changed = {k: compare(dest/k, values) for k, values in inputs.items()}
    bad = compare(dest, expected)
    actual = fingerprints(dest, set(expected)-{k for k in bad if not (dest/k).is_file()})
    result = dict(inputs=inputs, changed=changed, mismatch=bad, environment=info,
                  expected=expected, actual=actual)
    finish(dest, result)


def finish(dest, result):
    bad, changed = result['mismatch'], result['changed']
    (dest/'check.json').write_text(json.dumps(result, indent=2)+'\n')
    print(len(result['expected']), 'reports', bad, changed)
    if bad or any(changed.values()):
        raise ValueError('Есть расхождения')


if __name__ == '__main__':
    asyncio.run(main())
