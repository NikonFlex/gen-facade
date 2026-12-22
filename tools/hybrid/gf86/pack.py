"""Pack only the GF8.6 presentation and the 15 measured input facades."""

import json
import zipfile

import tools.hybrid.gf6.pack
from tools.hybrid.gf85 import pack
from tools.hybrid.gf86 import critic

README = """GF8.6 · Как исправить решение агента

Распакуйте архив. Запустите python3 start.py (в Windows — py start.py).
Нужны Python 3.9+ и браузер с WebGL. Сервер работает на вашем компьютере.
Для остановки нажмите Ctrl+C. Галерея показывает записанные решения.

На h02 в разделе «Свет и сад» сравните «Проверка текста» и «Больше действий».
На h11 выберите «Крыша и вход», «Больше действий», затем «Доработка входа».
Нажмите «Пример с поясом». Внизу страницы показаны ответы SmolVLM.
"""


def build():
    root = critic.ROOT
    site = root / "web"
    inputs = json.loads((site / "display.json").read_text())["checks"]
    if [(x["house"], x["option"]) for x in inputs] != critic.cases():
        raise ValueError("Incomplete image set")
    files = [f if f != "data.json" else "display.json" for f in pack.FILES]
    files += [f"views/{h}-{i}.png" for h, i in critic.cases()]
    tmp = root / "GF86.tmp"
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README)
        z.writestr("start.py", tools.hybrid.gf6.pack.START_PY.replace("GF6", "GF8.6"))
        for name in files:
            src = site / name
            if not src.is_file() or src.resolve() != site.resolve() / name:
                raise ValueError(name)
            z.write(src, "site/" + name)
    tmp.replace(root / "GF86.zip")


if __name__ == "__main__":
    build()
