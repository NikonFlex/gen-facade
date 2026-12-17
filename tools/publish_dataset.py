#!/usr/bin/env python3
"""Каталог выкладки набора (gf#391): одна команда собирает свою разметку, скрипты сбора,
настройки и генератор синтетики, лицензию и README — без картинок чертежей и моделей.

    python3 tools/publish_dataset.py <каталог>            собрать и проверить
    python3 tools/publish_dataset.py --verify-only <каталог>   проверить готовый (код 0 — чист)

Картинки ДОМ.РФ (условия сайта, п. 5.3) и модели BuildingNet не перераспространяются:
в выкладку идут только наши файлы из белого списка, их ловит `verify_release`.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Источники ручной разметки: папка под markup/ → название для README.
SOURCES = {
    "stroim": "строим.дом.рф",
    "freefarmhouse": "FreeFarmhouse",
    "solar-decathlon": "Solar Decathlon",
}
SCRIPTS = ("fetch_stroim.py", "fetch_solar_decathlon.py")
CONFIGS = ("synthetic.toml", "data.toml")
MANIFEST = "splits/manual_manifest.json"
# Имена и расширения файлов, которых в выкладке быть не может: листы и картинки источников,
# модели и разметка BuildingNet.
FORBIDDEN_NAMES = frozenset({
    "OBJ_MODELS", "component_labels.zip", "RESIDENTIALhouse_001", "train_split.txt",
})
FORBIDDEN_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".pdf", ".obj", ".mtl"})
# Сколько синтетических домов генерировать по умолчанию (перекрывается SYNTH_HOUSES).
SYNTHETIC_HOUSES = 500
# Уголёк у нарушений: строка проблемы не сливается с сообщениями об успехе.
CROSS = "✗"


class PublishError(Exception):
    """Выкладку собрать нельзя: каталог занят или пересекается с деревом входа."""


SCRIPT = """#!/bin/sh
# Синтетические дома набора (gf#391): план GenPlan и фасады всех сторон.
# Запускать из каталога выкладки: sh synthetic/generate_synthetic.sh
# Сколько домов — SYNTH_HOUSES (по умолчанию @HOUSES@).
set -eu
cd "$(dirname "$0")/.." || exit 1
genfacade -c synthetic synth -n "${SYNTH_HOUSES:-@HOUSES@}"
""".replace("@HOUSES@", str(SYNTHETIC_HOUSES))

README = """# Набор GenFacade: разметка коттеджей и синтетика

Набор для дипломной работы «Генерация векторных чертежей фасадов зданий» (ИТМО): наша
разметка реальных коттеджей, скрипты сбора листов, настройки и генератор синтетических
домов. Картинки чертежей и чужие модели в набор не входят — их собирает каждый сам по
шагам «Сборка с нуля».

## Состав и объём

| Источник | Папка | Домов |
|---|---|---|
{table}

Всего домов: **{total}**. У каждого дома — координаты окон, дверей, уровней и выводимых
элементов фасада (pt листа; у строим.дом.рф — метры), ссылка на лист и подпись источника.
Рядом с TOML — `LICENSE.md` источника, а части train/val/test и SHA-256 разметок
зафиксированы в `splits/manual_manifest.json`.

## Источники

- **FreeFarmhouse** — Jay Osborne (FreeFarmhouse), листы с archive.org; лицензия чертежей и
  производной разметки CC BY-SA 4.0; домов: {freefarmhouse}.
- **строим.дом.рф** — проекты ИЖС подрядчиков на сайте ДОМ.РФ; домов: {stroim}.
- **Solar Decathlon** — U.S. DOE Solar Decathlon (2011–2017); домов: {solar_decathlon}.
- **BuildingNet** — 3D-модели коттеджей; в набор не входят и не перераспространяются,
  используются только в некоммерческом исследовании.

## Как размечено

У дома отмечены этажи и уровни, окна и двери с рамами, цоколь, карниз, выводимые элементы
(подоконники, наличники, ставни, козырьки, вид двери), материал стен и цвет. Стороны и проёмы
сверены с планом. Разметка `строим.дом.рф` в основном AI-assisted (91 дом из 97): черновик
по листам и плану готовит Claude Sonnet по `BRIEF.md`, затем автор визуально просматривает
листы и правит замечания в `/markup`; 6 ранних домов размечены вручную. Независимый второй
разметчик для оценки согласия не привлекался.
Формат — `genfacade/schema.py`; проверка разметки на листах — `genfacade serve --markup markup`.

## Лицензии

| Что | Условия |
|---|---|
| Разметка FreeFarmhouse | CC BY-SA 4.0: производное от чертежей, с указанием автора |
| Разметка строим.дом.рф | только учебная работа; картинки ДОМ.РФ — п. 5.3, не выкладываются |
| Разметка Solar Decathlon | общественное достояние; `sd-ny-2011.toml` — учебная работа |
| Синтетика | CC0-1.0 (утверждено владельцем набора) |
| Код генератора | MIT License (см. `LICENSE` в корне репозитория) |
| BuildingNet | не перераспространяется: ни модели, ни разметка в набор не входят |

Полные условия — `LICENSE.md` рядом.

## Сборка с нуля

1. Поставить GenFacade из отдельной копии на ревизии этого набора:

   ```sh
   git clone https://github.com/NikonFlex/gen-facade.git
   cd gen-facade
   git checkout <ревизия>     # коммит, которым собран этот набор
   pip install -e .
   pip install Pillow pymupdf
   ```

2. Листы FreeFarmhouse: скачать PDF с archive.org (ссылка — поле `pdf` разметки) в
   `data/freefarmhouse/pdf/`.

3. Листы строим.дом.рф: `python3 tools/fetch_stroim.py get <номера проектов>` — кладёт
   картинки и лист PDF в `data/stroim/<проект>/`.

4. Листы Solar Decathlon: `python3 tools/fetch_solar_decathlon.py` — зеркало в
   `data/solar-decathlon/` со штампом общественного достояния в описи.

5. Собрать примеры реальных домов из разметки:

   ```sh
   genfacade -c synthetic manual
   ```

6. Сгенерировать синтетику — скриптом из набора или вручную:

   ```sh
   sh synthetic/generate_synthetic.sh
   genfacade -c synthetic synth -n {houses}
   ```

7. Проверить каталог выкладки перед публикацией:

   ```sh
   python3 tools/publish_dataset.py --verify-only <каталог>
   ```
"""

LICENSE = """# Лицензии набора GenFacade

Набор — наша разметка реальных коттеджей, скрипты сбора листов и синтетика. Картинки
чертежей и чужие модели в набор не входят: их каждый собирает сам.

## Наша разметка

### FreeFarmhouse — CC BY-SA 4.0

Координаты окон, дверей и уровней сняты с чертежей Jay Osborne (FreeFarmhouse, archive.org,
лицензия CC BY-SA 4.0). Разметка — производное от чертежей и распространяется под той же
лицензией CC BY-SA 4.0, с указанием автора; листы, собранные из неё, — тоже.

### строим.дом.рф — только для некоммерческой учебной работы

Условия сайта ДОМ.РФ — использование в личных некоммерческих целях, копирование и размещение
материалов — с согласия правообладателя (п. 5.3). Поэтому картинки и листы не выкладываются:
в наборе только наша авторская разметка для некоммерческой учебно-исследовательской работы
(ВКР ИТМО) со ссылкой на первоисточник; открытая лицензия на неё не назначается.

### Solar Decathlon — общественное достояние

Листы со штампом «COPYRIGHT: NONE: PROJECT IS PUBLIC DOMAIN» — общественное достояние, и
наша разметка по ним — тоже. Комплекты без штампа (например, `sd-ny-2011.toml`) размечены
для учебной работы; их листы не выкладываются.

## Синтетика и код генератора

По решению владельца набора утверждены **CC0-1.0** для сгенерированных домов и **MIT** для кода
генератора. Собственная разметка вне ограничений первоисточников — **CC BY 4.0**.

## BuildingNet

Модели BuildingNet не перераспространяются: ни OBJ-модели, ни их разметка в набор не входят;
использование — только в некоммерческом исследовании (условия BuildingNet не разрешают
коммерческое использование и перераспространение моделей).
"""


def _counts(root: Path) -> dict[str, int]:
    """Фактическое число домов источника — по файлам TOML в его папке разметки."""
    return {source: len(list((root / "markup" / source).glob("*.toml"))) for source in SOURCES}


def _readme_text(root: Path) -> str:
    """README с фактическими счётчиками и шагами сборки из каталога выкладки."""
    counts = _counts(root)
    table = "\n".join(f"| {SOURCES[source]} | `markup/{source}/` | {count} |"
                      for source, count in counts.items())
    return README.format(
        table=table,
        total=sum(counts.values()),
        stroim=counts["stroim"],
        freefarmhouse=counts["freefarmhouse"],
        solar_decathlon=counts["solar-decathlon"],
        houses=SYNTHETIC_HOUSES,
    )


def _is_forbidden(path: Path) -> bool:
    """Имя или расширение файла — из чёрного списка источников."""
    return path.name in FORBIDDEN_NAMES or path.suffix.lower() in FORBIDDEN_SUFFIXES


def _forbidden(release: Path) -> list[str]:
    """Файлы и каталоги выкладки, которых там быть не может: картинки и модели источников."""
    found = [path for path in release.rglob("*") if _is_forbidden(path)]
    return sorted(path.relative_to(release).as_posix() for path in found)


def _required() -> list[str]:
    """Обязательные файлы выкладки — по белому списку сборки."""
    files = ["README.md", "LICENSE.md", "synthetic/generate_synthetic.sh", MANIFEST]
    files += [f"markup/{source}/LICENSE.md" for source in SOURCES]
    files += [f"scripts/{name}" for name in SCRIPTS]
    files += [f"synthetic/{name}" for name in CONFIGS]
    return files


def verify_release(out_dir: Path) -> list[str]:
    """Нарушения готового каталога: запрещённые файлы и недостающие обязательные. Пусто — чисто."""
    release = Path(out_dir)
    if not release.is_dir():
        return [f"нет каталога выкладки: {release}"]
    problems = [f"запрещённый файл: {name}" for name in _forbidden(release)]
    problems += [f"нет обязательного файла: {name}" for name in _required()
                 if not (release / name).is_file()]
    return problems


def _check_target(out: Path, root: Path) -> None:
    """Отказ до записи: чужой непустой каталог и пересечение с деревом разметки целы."""
    origin = (root / "markup").resolve()
    target = out.resolve()
    if target == root.resolve() or target.is_relative_to(origin) or origin.is_relative_to(target):
        raise PublishError(f"каталог выкладки {out} нельзя брать: он пересекается с входом {root}")
    if target.exists() and not target.is_dir():
        raise PublishError(f"каталог выкладки {out} занят файлом")
    if target.is_dir() and any(target.iterdir()):
        raise PublishError(f"каталог выкладки {out} не пуст — чужое не удаляю")


def _copy_from(target: Path, source: Path, names: tuple[str, ...]) -> None:
    """Скопировать файлы из source в target байт в байт, под теми же именами."""
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copyfile(source / name, target / name)


def _copy_markup(out: Path, root: Path) -> None:
    """Только наша разметка: TOML домов и LICENSE.md источника, без BRIEF и проверок."""
    for source in SOURCES:
        origin = root / "markup" / source
        names = tuple(path.name for path in origin.glob("*.toml")) + ("LICENSE.md",)
        _copy_from(out / "markup" / source, origin, names)


def build_release(out_dir: Path, root: Path = ROOT) -> Path:
    """Собрать каталог выкладки по белому списку; чужой каталог и входное дерево не трогает."""
    out = Path(out_dir)
    _check_target(out, root)
    out.mkdir(parents=True, exist_ok=True)
    _copy_markup(out, root)
    _copy_from(out / "scripts", root / "tools", SCRIPTS)
    _copy_from(out / "synthetic", root / "genfacade" / "config", CONFIGS)
    _copy_from(out / "splits", root / "splits", ("manual_manifest.json",))
    script = out / "synthetic" / "generate_synthetic.sh"
    script.write_text(SCRIPT, encoding="utf-8")
    script.chmod(0o755)
    (out / "LICENSE.md").write_text(LICENSE, encoding="utf-8")
    (out / "README.md").write_text(_readme_text(root), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    """CLI: собрать каталог с автопроверкой или проверить готовый (`--verify-only`)."""
    parser = argparse.ArgumentParser(description="Каталог выкладки набора GenFacade (gf#391).")
    parser.add_argument("out_dir", type=Path, help="каталог выкладки")
    parser.add_argument("--verify-only", action="store_true",
                        help="не собирать, только проверить готовый каталог")
    args = parser.parse_args(argv)
    if not args.verify_only:
        try:
            build_release(args.out_dir)
        except PublishError as error:
            print(error, file=sys.stderr)
            return 1
        print(f"каталог выкладки собран: {args.out_dir}")
    problems = verify_release(args.out_dir)
    for problem in problems:
        print(f"{CROSS} {problem}")
    if problems:
        return 1
    print("выкладка чистая: запрещённых файлов нет, обязательные на месте")
    return 0


if __name__ == "__main__":
    sys.exit(main())
