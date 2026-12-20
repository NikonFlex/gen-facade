"""F33. Одна автономная страница просмотра F29–30 с исходными байтами GLB."""
import base64
import json
import re
from html import escape

from tools.hybrid.fresh import intake_page, measured_gallery
from tools.hybrid.fresh.reproduce import DOC, ROOT, compare, fingerprints

MODULES = ('three.module.js', 'BufferGeometryUtils.js', 'GLTFLoader.js', 'contours.mjs')
DIRECTORY = ROOT/'portable'


def data(mime, content):
    return 'data:'+mime+';base64,'+base64.b64encode(content).decode('ascii')


def verify(folder, manifest):
    measured_gallery.check(folder)
    if set(manifest) != measured_gallery.files() or compare(folder, manifest):
        raise ValueError('Версии исходных файлов и описи F31 различаются')


def remap(text):
    def replace(match):
        if match[1] not in MODULES:
            raise ValueError(match[1])
        return "from '"+match[1]+"'"

    return re.sub(r"from '\./([^']+)'", replace, text)


def substitute(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def imports(folder):
    mapping = {}
    for name in MODULES:
        content = remap((folder/name).read_text())
        if name == 'contours.mjs':
            report = data('application/json', (folder/'facade-check.json').read_bytes())
            content = substitute(content, "'facade-check.json'", json.dumps(report))
        mapping[name] = data('text/javascript', content.encode())
    return '<script type="importmap">'+json.dumps({'imports': mapping})+'</script>'


def viewer(folder):
    code = remap((folder/'measured_ui.mjs').read_text())
    models = {k: data('model/gltf-binary', (folder/(k+'.glb')).read_bytes())
              for k in ('lev2', 'lev3', 'cottage')}
    code = substitute(code, "loader.loadAsync(name+'.glb')", "loader.loadAsync(files[name])")
    lookup = "(draft()?'cottage':state.id)"
    code = substitute(code, lookup+"+'.glb'", 'files['+lookup+']')
    return '<script type="module">const files='+json.dumps(models)+';\n'+code+'</script>'


def page(folder):
    verify(folder, json.loads((DOC/'measured-gallery.json').read_text()))
    markup = (folder/'index.html').read_text()
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none';
style-src 'unsafe-inline'; script-src 'unsafe-inline' data:; connect-src data: blob:;
img-src data: blob:; base-uri 'none'; form-action 'none'">"""
    style = '<style>'+(folder/'measured.css').read_text()+'</style>'
    markup = substitute(markup, '<link rel="stylesheet" href="measured.css">', policy+style)
    license_text = escape((folder/'three-license.txt').read_text())
    credit = '<details><summary>Three.js · MIT</summary><pre>'+license_text+'</pre></details>'
    credit = credit.replace('<pre>', '<pre style="white-space:pre-wrap">')
    return substitute(markup, '<script type="module" src="measured_ui.mjs"></script>',
                      credit+imports(folder)+viewer(folder))


def main():
    pages = {'models.html': page(ROOT/'measured'), 'intake.html': intake_page.page()}
    DIRECTORY.mkdir(exist_ok=True)
    if DIRECTORY.is_symlink() or any(
            x.name not in pages or x.is_symlink() or not x.is_file() for x in DIRECTORY.iterdir()):
        raise ValueError('Проверить содержимое каталога portable')
    for name, text in pages.items():
        (DIRECTORY/name).write_text(text)
    hashes = fingerprints(DIRECTORY, pages)
    (DOC/'portable.json').write_text(json.dumps(hashes, indent=2)+'\n')
    print(hashes)


if __name__ == '__main__':
    main()
