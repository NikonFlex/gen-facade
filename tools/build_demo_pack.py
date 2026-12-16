"""Сборка демонстрационного набора из 9 домов для показа научрукам (gf#660).

Набор покрывает:
- 7 максимально контрастных архитектурных стилей (classic, modern, chalet, barnhouse,
  mediterranean, russian_timber, english) на разных формах планов;
- 1 дом, построенный по входной 3D-модели (.obj);
- 1 дом с переносом стиля и палитры по фотореференсу (с превью фото в левом чате Studio).

Примеры запуска:
  python3 tools/build_demo_pack.py --dry-run
  python3 tools/build_demo_pack.py --stub --out-dir /tmp/demo-check
  python3 tools/build_demo_pack.py --out-dir outputs/runs
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from genfacade import config, pipeline, revisions
from genfacade.models.step1_lora import ADAPTER_ENV_VAR
from genfacade.models.step1_reference import ENV_REF_VLM
from genfacade.schema import Mode
from genfacade.viewer.edit import _handle_reference_edit

ROOT = Path(__file__).resolve().parent.parent
PRESETS = ROOT / "tests" / "fixtures" / "presets"
DEFAULT_REF_PHOTO = ROOT / "data" / "stroim" / "100804" / "facade0.jpg"


class DemoKind(StrEnum):
    """Тип демонстрационного примера в наборе."""

    STYLE = "style"
    OBJ3D = "obj3d"
    PHOTO_REF = "photo_ref"


@dataclass(frozen=True)
class DemoCase:
    """Описание одного демонстрационного дома."""

    run_id: str
    title: str
    kind: DemoKind
    plan: str
    text: str
    mode: Mode = Mode.WITH_OPENINGS
    ref_prompt: str = ""


DEMO_CASES: tuple[DemoCase, ...] = (
    DemoCase(
        run_id="demo-01-classic-L-mansard",
        title="Классический (L-план, мансарда, русты, филёнчатые ставни)",
        kind=DemoKind.STYLE,
        plan="05_L_classic_12x10.svg",
        text=(
            "Двухэтажный дом в классическом стиле с мансардной крышей, рустами по углам, "
            "колониальными окнами, филёнчатыми ставнями и наличниками с сандриком"
        ),
    ),
    DemoCase(
        run_id="demo-02-modern-U-flat",
        title="Модерн (П-план, плоская крыша, панорамные окна, без ставен)",
        kind=DemoKind.STYLE,
        plan="08_U_courtyard_14x10.svg",
        text=(
            "Двухэтажный дом в стиле модерн с плоской крышей, панорамными окнами в пол, "
            "стеклянными ограждениями, без ставен и наличников"
        ),
    ),
    DemoCase(
        run_id="demo-03-chalet-L-fachwerk",
        title="Шале (L-план, широкие свесы, фахверк, дощатые ставни)",
        kind=DemoKind.STYLE,
        plan="06_L_large_14x11.svg",
        text=(
            "Двухэтажный дом в стиле шале с пологой двускатной крышей и широкими свесами, "
            "фахверком, широкими наличниками и дощатыми ставнями"
        ),
    ),
    DemoCase(
        run_id="demo-04-barnhouse-gable",
        title="Барнхаус (вытянутый план, двускатная без свесов, панорамное остекление)",
        kind=DemoKind.STYLE,
        plan="04_barnhouse_15x7.svg",
        text=(
            "Двухэтажный барнхаус с крутой двускатной крышей без свесов, тёмной отделкой, "
            "панорамными окнами без переплётов, без наличников и ставен"
        ),
    ),
    DemoCase(
        run_id="demo-05-mediterranean-U-villa",
        title="Средиземноморский (П-план, вальмовая черепица, арочные окна, жалюзийные ставни)",
        kind=DemoKind.STYLE,
        plan="09_U_wide_16x10.svg",
        text=(
            "Двухэтажная вилла в средиземноморском стиле с вальмовой черепичной крышей, "
            "арочными окнами, жалюзийными ставнями и лучковыми наличниками"
        ),
    ),
    DemoCase(
        run_id="demo-06-russian-timber",
        title="Русский бревенчатый (сруб, резные наличники с сандриком, дощатые ставни)",
        kind=DemoKind.STYLE,
        plan="03_square_10x10.svg",
        text=(
            "Двухэтажный русский бревенчатый дом из сруба с двускатной крышей, "
            "резными наличниками с сандриком и дощатыми ставнями"
        ),
    ),
    DemoCase(
        run_id="demo-07-english-georgian",
        title="Английский георгианский (3 этажа, кирпич, пилястры, колониальные окна)",
        kind=DemoKind.STYLE,
        plan="10_T_manor_14x11.svg",
        text=(
            "Трёхэтажный английский георгианский особняк из кирпича с полувальмовой крышей, "
            "пилястрами и колониальными окнами без ставен"
        ),
    ),
    DemoCase(
        run_id="demo-08-obj3d-gable-american",
        title="Вход 3D-модель OBJ (американский стиль, двускатная крыша, жалюзийные ставни)",
        kind=DemoKind.OBJ3D,
        plan="demo_house_gable.obj",
        text=(
            "Двухэтажный американский дом с двускатной крышей, колониальными окнами, "
            "жалюзийными ставнями и широкими белыми наличниками"
        ),
        mode=Mode.BLIND,
    ),
    DemoCase(
        run_id="demo-09-photo-reference",
        title="Генерация по фотореференсу (превью фото в левом чате Studio)",
        kind=DemoKind.PHOTO_REF,
        plan="01_compact_8x7.svg",
        text="Двухэтажный загородный дом с двускатной крышей",
        ref_prompt="Перенести стиль и палитру с фотореференса",
    ),
)


def write_gable_obj(path: Path) -> Path:
    """Построить чистую 3D-модель двухэтажного дома с двускатной крышей (12×8 м, Y вверх)."""
    w, d, eaves, ridge = 12.0, 8.0, 6.0, 8.5
    vertices = [
        (0.0, 0.0, 0.0), (w, 0.0, 0.0), (w, 0.0, d), (0.0, 0.0, d),
        (0.0, eaves, 0.0), (w, eaves, 0.0), (w, eaves, d), (0.0, eaves, d),
        (0.0, ridge, d / 2), (w, ridge, d / 2),
    ]
    faces = [
        (1, 2, 3, 4), (5, 8, 9), (6, 10, 7), (5, 6, 10, 9), (8, 9, 10, 7),
        (1, 2, 6, 5), (4, 8, 7, 3), (1, 5, 8, 4), (2, 3, 7, 6),
    ]
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in vertices]
    lines += [f"f {' '.join(str(i) for i in face)}" for face in faces]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _fallback_photo_bytes() -> bytes:
    """Минимальное синтетическое фото фасада, если локальный датасет stroim не скачан."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (240, 180), (145, 190, 225))
    draw = ImageDraw.Draw(img)
    draw.polygon([(20, 78), (120, 24), (220, 78)], fill=(120, 48, 36))
    draw.rectangle((34, 78, 206, 156), fill=(228, 212, 184))
    draw.rectangle((34, 146, 206, 166), fill=(104, 96, 88))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _load_ref_photo(photo_path: Path | None) -> tuple[bytes, str]:
    chosen = photo_path or DEFAULT_REF_PHOTO
    if chosen.is_file():
        return chosen.read_bytes(), chosen.name
    return _fallback_photo_bytes(), "demo_reference.jpg"


def _prepare_out_dir(out_dir: Path, run_id: str) -> Path:
    target = out_dir / run_id
    if target.exists():
        shutil.rmtree(target)
    return target


def build_case(
    case: DemoCase,
    out_dir: Path,
    cfg: config.Config,
    *,
    obj_path: Path | None = None,
    ref_photo: Path | None = None,
) -> Path:
    """Сгенерировать один демонстрационный прогон в `out_dir / case.run_id`."""
    target = _prepare_out_dir(out_dir, case.run_id)
    if case.kind is DemoKind.OBJ3D:
        return _build_obj_case(case, target, cfg, obj_path)
    plan_file = PRESETS / case.plan
    req = pipeline.PlanRun(plan=plan_file.name, text=case.text, mode=case.mode)
    folder = pipeline.generate(req, plan_file.read_text(encoding="utf-8"), target, cfg)
    if case.kind is DemoKind.PHOTO_REF:
        photo_bytes, filename = _load_ref_photo(ref_photo)
        with revisions.locked(folder):
            _handle_reference_edit(folder, cfg, photo_bytes, case.ref_prompt, filename)
    return folder


def _build_obj_case(
    case: DemoCase, target: Path, cfg: config.Config, obj_path: Path | None
) -> Path:
    if obj_path is not None and obj_path.is_file():
        req = pipeline.PlanRun(plan=obj_path.name, text=case.text, mode=case.mode)
        return pipeline.generate(req, obj_path, target, cfg)
    with tempfile.TemporaryDirectory() as tmp:
        generated_obj = write_gable_obj(Path(tmp) / case.plan)
        req = pipeline.PlanRun(plan=generated_obj.name, text=case.text, mode=case.mode)
        return pipeline.generate(req, generated_obj, target, cfg)


def _post_json(url: str, payload: dict, auth_header: str | None = None) -> dict:
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"Ожидается http(s) URL, получено: {url}")
    headers = {"Content-Type": "application/json"}
    if auth_header:
        headers["Authorization"] = auth_header
    req = urllib.request.Request(  # noqa: S310
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def build_case_remote(
    case: DemoCase,
    api_url: str,
    *,
    auth_header: str | None = None,
    obj_path: Path | None = None,
    ref_photo: Path | None = None,
) -> str:
    """Создать демонстрационный дом через HTTP API живого Studio (например, на Orange)."""
    base = api_url.rstrip("/")
    if case.kind is DemoKind.OBJ3D:
        if obj_path is not None and obj_path.is_file():
            raw = obj_path.read_bytes()
            name = obj_path.name
        else:
            with tempfile.TemporaryDirectory() as tmp:
                generated = write_gable_obj(Path(tmp) / case.plan)
                raw = generated.read_bytes()
                name = generated.name
        res = _post_json(
            f"{base}/api/runs/upload",
            {
                "filename": name,
                "content_b64": base64.b64encode(raw).decode("ascii"),
                "text": case.text,
                "mode": case.mode.value,
            },
            auth_header=auth_header,
        )
        return str(res["id"])
    plan_file = PRESETS / case.plan
    res = _post_json(
        f"{base}/api/runs",
        {
            "plan_run": {
                "plan": plan_file.name,
                "text": case.text,
                "mode": case.mode.value,
            },
            "svg": plan_file.read_text(encoding="utf-8"),
        },
        auth_header=auth_header,
    )
    run_id = str(res["id"])
    if case.kind is DemoKind.PHOTO_REF:
        photo_bytes, filename = _load_ref_photo(ref_photo)
        _post_json(
            f"{base}/api/runs/{run_id}/edit-reference",
            {
                "photo_b64": base64.b64encode(photo_bytes).decode("ascii"),
                "filename": filename,
                "prompt": case.ref_prompt,
            },
            auth_header=auth_header,
        )
    return run_id


def select_cases(only: list[str] | None) -> list[DemoCase]:
    """Отфильтровать кейсы по подстроке `run_id` (или вернуть все 9)."""
    if not only:
        return list(DEMO_CASES)
    return [c for c in DEMO_CASES if any(tok in c.run_id for tok in only)]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Сборка 9 демонстрационных домов для Studio.")
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="Папка прогонов (по умолчанию outputs/runs из конфига).")
    parser.add_argument("--api-url", default=None,
                        help="URL Studio (http://127.0.0.1:18015) для сборки через API.")
    parser.add_argument("--api-user", default=None,
                        help="Basic Auth user:pass для --api-url (если нужен).")
    parser.add_argument("--only", nargs="+", default=None,
                        help="Фильтр по части run_id (например: classic obj3d photo).")
    parser.add_argument("--obj", type=Path, default=None,
                        help="Своя 3D-модель .obj для demo-08-obj3d (по умолчанию встроенный дом).")
    parser.add_argument("--ref-photo", type=Path, default=None,
                        help="Своё фото фасада для demo-09-photo-reference.")
    parser.add_argument("--stub", action="store_true",
                        help="Отключить QLoRA/VLM (быстрая проверка структуры на CPU).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Показать план генерации из 9 домов без запуска.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    cases = select_cases(args.only)
    if args.dry_run:
        for idx, case in enumerate(cases, start=1):
            print(f"{idx}. [{case.kind.value:9}] {case.run_id} — {case.title}")
        print(f"Всего: {len(cases)}")
        return 0
    if args.api_url:
        auth = None
        if args.api_user:
            token = base64.b64encode(args.api_user.encode("utf-8")).decode("ascii")
            auth = f"Basic {token}"
        for idx, case in enumerate(cases, start=1):
            run_id = build_case_remote(
                case,
                args.api_url,
                auth_header=auth,
                obj_path=args.obj,
                ref_photo=args.ref_photo,
            )
            print(f"[{idx}/{len(cases)}] {case.run_id} -> {run_id}", flush=True)
        return 0
    if args.stub:
        os.environ[ADAPTER_ENV_VAR] = ""
        os.environ.pop(ENV_REF_VLM, None)
    cfg = config.load()
    out_dir = args.out_dir or cfg.viewer.paths.runs_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    for idx, case in enumerate(cases, start=1):
        folder = build_case(case, out_dir, cfg, obj_path=args.obj, ref_photo=args.ref_photo)
        sheet = pipeline.read_sheet(folder)
        style = sheet.spec.style if sheet is not None else "FAIL"
        print(f"[{idx}/{len(cases)}] {case.run_id}: style={style} -> {folder}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
