"""F27. Зафиксировать все байты после проверки 18 вариантов выгрузки."""
import json
import shutil

from tools.hybrid.fresh.gallery import VIEW, check, viewer_files
from tools.hybrid.fresh.reproduce import DOC, ROOT, fingerprints


def main():
    check(VIEW, partial=True)
    shutil.copyfile(ROOT/'export/files/trace-given.glb', VIEW/'cottage.glb')
    check(VIEW)
    hashes = fingerprints(VIEW, viewer_files())
    write_manifest('gallery-check.json', hashes)


def write_manifest(name, hashes):
    (DOC/name).write_text(json.dumps(hashes, indent=2)+'\n')
    print(len(hashes), 'files')


if __name__ == '__main__':
    main()
