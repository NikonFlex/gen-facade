"""Одна переносимая карточка без внешних ресурсов и отправки файлов."""
from tools.hybrid.fresh.reproduce import CODE, ROOT, digest


def page():
    scripts = []
    for module in ('panel.mjs', 'intake.mjs', 'intake_ui.mjs'):
        source = (CODE/module).read_text()
        lines = [line for line in source.splitlines() if not line.startswith('import ')]
        scripts.extend(lines)
    text = (CODE/'intake.html').read_text()
    text = text.replace('/* style */', (CODE/'intake.css').read_text())
    text = text.replace('/* scripts */', '\n'.join(scripts))
    if text.count('</script>') != 1 or 'import ' in text:
        raise ValueError('Ожидался один встроенный модуль')
    return text


if __name__ == '__main__':
    dest = ROOT/'intake'
    dest.mkdir(exist_ok=True)
    file = dest/'index.html'
    if dest.is_symlink() or file.is_symlink() or set(dest.iterdir()) - {file}:
        raise ValueError('В каталоге должны быть только файлы просмотра')
    file.write_text(page())
    print(digest(file))
