"""Детерминированная сборка диалогов шага 1 из шаблонов и онтологии."""

import random
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from genfacade import color_harmony
from genfacade.config import Config, StyleRule
from genfacade.models import ontology
from genfacade.models.step1_schema import SIDE_CODE, DoorKind, MaterialPatch, Step1Response
from genfacade.schema import (
    ColumnStyle,
    DeckMaterial,
    PaletteRole,
    PorchKind,
    RailingStyle,
    RoofKind,
    Split,
    Trim,
    WallDecorKind,
    WindowGrid,
    WorldSide,
)
from genfacade.train.step1_phrases import (
    ALL_SIDES,
    DATA,
    SYSTEM_PROMPT,
    UNSUPPORTED_FEATURES,
    bank,
    roof_forms,
    roof_phrases,
    side_name,
)
from genfacade.train.step1_records import (
    ALL_MODES,
    ALL_ROOFS,
    ALL_WALL_OPS,
    REQUEST_SPLIT,
    STATE_HEADER,
    CorpusRecord,
    CorpusStats,
    LangKind,
    ModeKind,
    normalize_prompt,
    read_jsonl,
    validate_corpus,
    write_jsonl,
)

__all__ = [
    "ALL_MODES", "ALL_ROOFS", "ALL_SIDES", "ALL_WALL_OPS", "REQUEST_SPLIT", "STATE_HEADER",
    "SYSTEM_PROMPT", "UNSUPPORTED_FEATURES", "CorpusRecord", "CorpusStats", "LangKind",
    "ModeKind", "build_records", "normalize_prompt", "read_jsonl", "validate_corpus", "write_jsonl",
]


class ShortTrait(StrEnum):
    ADD_PORCH = "add_porch"
    ADD_PANORAMIC = "add_panoramic"
    MAT_BRICK = "mat_brick"
    MAT_STUCCO = "mat_stucco"
    MAT_WOOD = "mat_wood"
    DARK_ROOF = "dark_roof"
    ADD_SHUTTERS = "add_shutters"
    ADD_CHIMNEY = "add_chimney"


def __getattr__(name: str):
    return bank(name)


SHORT_TRAITS = tuple((ShortTrait(key), ru, en, value)
                     for key, ru, en, value in DATA["short_traits"])
STYLE_PHRASES = DATA["style_phrases"]
IMPLICIT_STYLE_PHRASES = DATA["implicit_style_phrases"]
ENV_PHRASES = DATA["env_phrases"]
COLUMN_PHRASES = DATA["column_phrases"]
RAILING_PHRASES = DATA["railing_phrases"]
DECK_PHRASES = DATA["deck_phrases"]
WALL_DECOR_PHRASES = ontology.phrases("wall_decor", WallDecorKind)
GRID_PHRASES = ontology.phrases("window_grid", WindowGrid)
DOOR_PHRASES = ontology.phrases("door", DoorKind)
CANOPY_PHRASES = ontology.phrases("canopy", str)
FLOOR_RU = {int(k): tuple(v) for k, v in DATA["floor_ru"].items()}
FLOOR_EN = {int(k): tuple(v) for k, v in DATA["floor_en"].items()}
TYPO_REPLACEMENTS = DATA["typo_replacements"]
COLLOQUIAL_PREFIXES = DATA["colloquial_prefixes"]
_VARIANTS = {
    "wall_decor": WALL_DECOR_PHRASES, "window_grid": GRID_PHRASES,
    "door_kind": DOOR_PHRASES, "canopy": CANOPY_PHRASES, "environment": ENV_PHRASES,
}


@dataclass(frozen=True)
class _GenContext:
    """Общие справочники и ГПСЧ для генерации записей одного сплита."""

    held_out: bool
    styles: list[str]
    envs: list[str]
    cfg: Config
    rng: random.Random


def build_records(
    count: int,
    *,
    seed: int,
    prefix: str,
    cfg: Config,
    split: Split | None = None,
    exclude_prompts: set[tuple[str, str]] | None = None,
) -> list[CorpusRecord]:
    """Пулы шаблонов выбирает split. Для прежнего CLI его задаёт префикс train/test."""
    if count <= 0:
        raise ValueError(f"count должен быть > 0, получено {count}")
    rng = random.Random(seed)  # noqa: S311
    ctx = _GenContext(
        held_out=(split is Split.TEST if split is not None else prefix == Split.TEST.value),
        styles=sorted(cfg.styles.styles),
        envs=sorted(cfg.drawing.house3d.environments),
        cfg=cfg,
        rng=rng,
    )
    mode_slots = _schedule_modes(count)
    lang_slots = _schedule_langs(count, rng)

    records: list[CorpusRecord] = []
    seen: set[tuple[str, str]] = set(exclude_prompts) if exclude_prompts else set()
    counters: Counter[str] = Counter()

    for idx, (mode, lang) in enumerate(zip(mode_slots, lang_slots, strict=True)):
        slot_num = counters[mode]
        counters[mode] += 1
        rec_id = f"{prefix}-{idx + 1:05d}"
        for attempt in range(80):
            draft = _Draft(ctx, lang, slot_num + attempt)
            rec = draft.build(rec_id, mode)
            key = (mode, normalize_prompt(rec.prompt))
            if key not in seen:
                seen.add(key)
                records.append(rec)
                break
        else:
            raise RuntimeError(f"Не удалось сгенерировать уникальный промпт для {rec_id}")
    return records


def _schedule_modes(count: int) -> list[ModeKind]:
    """Распределение v2: 42 % create, 40 % edit, 6 % unsupported, 7 % mixed, 5 % safety."""
    n_create = round(count * 0.42)
    n_edit = round(count * 0.40)
    n_unsupported = max(1, round(count * 0.06))
    n_mixed = max(1, round(count * 0.07))
    n_safety = max(1, count - n_create - n_edit - n_unsupported - n_mixed)
    slots: list[ModeKind] = (
        [ModeKind.CREATE] * n_create
        + [ModeKind.EDIT] * n_edit
        + [ModeKind.UNSUPPORTED] * n_unsupported
        + [ModeKind.MIXED] * n_mixed
        + [ModeKind.SAFETY] * n_safety
    )
    return slots[:count]


def _schedule_langs(count: int, rng: random.Random) -> list[LangKind]:
    """Распределение языков: 75 % ru, 25 % en."""
    n_en = round(count * 0.25)
    langs: list[LangKind] = [LangKind.RU] * (count - n_en) + [LangKind.EN] * n_en
    rng.shuffle(langs)
    return langs


def _maybe_add_human_noise(prompt: str, lang: LangKind, rng: random.Random) -> str:
    """С ~15 % вероятностью внести реалистичную опечатку или разговорное вводное."""
    if rng.random() >= 0.15:
        return prompt
    lang_idx = 0 if lang is LangKind.RU else 1
    low = prompt.lower()
    matches = [(src, dst) for src, dst in TYPO_REPLACEMENTS[lang_idx] if src in low]
    if matches and rng.random() < 0.65:
        src, dst = rng.choice(matches)
        idx = low.find(src)
        return prompt[:idx] + dst + prompt[idx + len(src):]
    prefix = rng.choice(COLLOQUIAL_PREFIXES[lang_idx])
    if prompt and prompt[0].isupper():
        return prefix + prompt[0].lower() + prompt[1:]
    return prefix + prompt


def _pick_harmonious_palette(
    style: str,
    cfg: Config,
    rng: random.Random,
) -> tuple[dict[PaletteRole, MaterialPatch], str | None]:
    """Подобрать гармоничную палитру OKLCH (score >= MIN_SCORE) для стиля."""
    rule: StyleRule = cfg.styles.styles[style]
    theme = rng.choice(rule.theme)
    colors, score = color_harmony.varied_palette(rng, theme.colors, style)
    if score < color_harmony.MIN_SCORE:
        colors = dict(theme.colors)
    materials = {
        role: MaterialPatch(kind=_weighted_pick(weights, rng), color=colors[role])
        for role, weights in rule.palette.items()
    }
    return materials, theme.accent_trim


def _weighted_pick(weights: dict[str, float], rng: random.Random) -> str:
    keys = list(weights)
    return rng.choices(keys, [weights[k] for k in keys])[0]


def _make_state(style: str, ctx: _GenContext) -> dict[str, object]:
    """Синтетический компактный `Step1State` в формате `extract_step1_state`."""
    rng = ctx.rng
    rule = ctx.cfg.styles.styles[style]
    roof_kind = rng.choice(ALL_ROOFS)
    pitch = 0.0 if roof_kind is RoofKind.FLAT else rule.pitch_deg.get(roof_kind, 28.0)
    materials, accent_trim = _pick_harmonious_palette(style, ctx.cfg, rng)
    lengths = (round(rng.uniform(7.5, 13.0), 1), round(rng.uniform(6.0, 10.5), 1))
    sides = [
        dict(index=i, world_side=side.value, code=SIDE_CODE[side], length_m=lengths[i % 2],
             has_entrance=i == 0, windows=rng.randint(1, 4), doors=int(i == 0))
        for i, side in enumerate(WorldSide)
    ]
    return {
        "style": style,
        "floors": rng.choice((1, 2, 2, 3)),
        "wing_floors": None,
        "roof_kind": roof_kind.value,
        "roof_pitch_deg": pitch,
        "gable_over_entrance": rng.choice((True, False)),
        "materials": {
            role.value: {"kind": mp.kind, "color": mp.color}
            for role, mp in materials.items()
        },
        "accent_trim": accent_trim,
        "door_kind": _weighted_pick(rule.trim.door, rng),
        "shutters": rng.choice((True, False)),
        "casing": rng.choice((True, False)),
        "canopy": _weighted_pick(rule.trim.canopy, rng),
        "porch_roof": rng.choice((True, False)),
        "gutters": rng.choice((True, False)),
        "chimneys": rng.randint(0, 2),
        "skylights": rng.choice((0, 0, 2)),
        "dormers": rng.choice((0, 0, 1)),
        "sides": sides,
    }


@dataclass
class _Draft:
    ctx: _GenContext
    lang: LangKind
    slot: int
    patch: dict[str, Any] = field(default_factory=dict)
    ops: list[dict] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)
    reply: str = ""

    @property
    def rng(self) -> random.Random:
        return self.ctx.rng

    @property
    def i(self) -> int:
        return int(self.lang is LangKind.EN)

    def text(self, key: str, **values) -> str:
        pool = DATA["text"][key][self.i]
        template = self.rng.choice(pool) if isinstance(pool, list) else pool
        return template.format(**values)

    def build(self, rec_id: str, mode: ModeKind) -> CorpusRecord:
        if mode is not ModeKind.CREATE and (mode is not ModeKind.SAFETY or self.rng.random() < 0.5):
            self.state = _make_state(self.rng.choice(self.ctx.styles), self.ctx)
        if self.ctx.held_out:
            prompt = self.held(mode)
        else:
            prompt = self.train(mode)
            prompt = _maybe_add_human_noise(prompt, self.lang, self.rng)
        if self.labels and mode in (ModeKind.MIXED, ModeKind.UNSUPPORTED) and not self.reply:
            self.reply = self.text("refusal", labels=", ".join(self.labels))
        response = Step1Response.model_validate(dict(
            patch=self.patch, wall_ops=self.ops, unsupported=self.labels,
            reply=self.reply or self.text("done"),
        ))
        return CorpusRecord(rec_id, mode, self.lang, self.state or None, prompt, response)

    def held(self, mode: ModeKind) -> str:
        if mode is ModeKind.SAFETY:
            self.labels.append("offtopic")
            self.reply = DATA["safety_reply"]["offtopic"][self.i]
            return self.text("held_safety", topic=self.text("held_topic"),
                             day=self.rng.randint(1, 31))
        clauses = []
        if mode is not ModeKind.UNSUPPORTED:
            kind = self.rng.choice(ALL_ROOFS)
            roof = DATA["held_roofs"][kind][self.i].format(adj=ontology.ROOF_RU[kind].split()[0])
            self.patch.update(roof_kind=kind)
            if mode is ModeKind.CREATE:
                self.patch.update(floors=self.rng.randint(1, 3),
                                  style=self.rng.choice(self.ctx.styles))
                return self.text("held_house", lead=self.text("held_create"),
                                 roof=roof, **self.patch)
            self.patch.update(chimneys=self.rng.randint(0, 3), skylights=self.rng.randint(0, 6))
            clauses.append(self.text("held_change", lead=self.text("held_edit"), roof=roof,
                                     **self.patch))
        if mode in (ModeKind.UNSUPPORTED, ModeKind.MIXED):
            item = self.rng.choice(UNSUPPORTED_FEATURES)
            self.labels.append(item[0])
            clauses.append(self.text("held_unsupported") + " " + item[self.i + 1][-1])
        return ". ".join(clauses)

    def train(self, mode: ModeKind) -> str:
        if mode is ModeKind.CREATE:
            return self.create()
        if mode is ModeKind.SAFETY:
            return self.safety()
        if mode is ModeKind.UNSUPPORTED:
            return self.unsupported()
        edit = self.edit()
        self.reply = self.text("edit_reply", summary=edit.rstrip("."))
        if mode is ModeKind.EDIT:
            return edit
        extra = self.unsupported()
        self.reply += " " + self.text("refusal", labels=", ".join(self.labels))
        return edit + " " + extra

    def palette(self, style: str) -> None:
        materials, accent = _pick_harmonious_palette(style, self.ctx.cfg, self.rng)
        self.patch.update(materials=materials)
        if accent:
            self.patch.update(accent_trim=accent)

    def create(self) -> str:
        n = self.slot
        style = self.ctx.styles[n % len(self.ctx.styles)]
        kind = ALL_ROOFS[n % len(ALL_ROOFS)]
        floors = self.rng.choice((1, 2, 2, 3))
        if n >= max(len(self.ctx.styles), len(self.ctx.envs)):
            style, kind = self.rng.choice(self.ctx.styles), self.rng.choice(ALL_ROOFS)
        self.patch.update(style=style, roof_kind=kind, floors=floors)
        lead = self.rng.choice(DATA["create_openers_" + self.lang])
        floor = self.rng.choice((FLOOR_RU, FLOOR_EN)[self.i][floors])
        if n < max(len(self.ctx.styles), len(self.ctx.envs)) or n % 10 < 5:
            body = self.detailed(style, kind, floor)
        elif n % 10 == 5:
            body = self.vivid(create=True)
        elif n % 10 == 6:
            body = self.negative(lead, floor, kind)
            lead = ""
        else:
            lead = self.rng.choice(DATA["ultra_openers"][self.i])
            body = self.short(floor)
        if "materials" not in self.patch:
            self.palette(self.patch["style"])
        self.reply = self.text("create_reply", **self.patch)
        prompt = f"{lead} {body}.".strip()
        if n % 5 == 0:
            symmetry = n % 2 == 0
            density = (25, 45, 70)[n % 3]
            self.patch.update(front_symmetry=symmetry, glazing_density=density / 100)
            word = DATA["text"]["symmetry"][self.i][int(symmetry)]
            prompt += " " + self.text("front", symmetry=word, density=density)
        return prompt

    def detailed(self, style: str, kind: RoofKind, floor: str) -> str:
        bank = self.rng.choice((STYLE_PHRASES, IMPLICIT_STYLE_PHRASES))
        parts = [floor, self.rng.choice(bank[style][self.i])]
        if self.i:
            parts.append(self.rng.choice(DATA["roof_en"][kind]))
        else:
            parts.append(self.rng.choice(roof_phrases(kind)))
        env = self.ctx.envs[self.slot % len(self.ctx.envs)]
        self.patch.update(environment=env)
        parts.append(ENV_PHRASES[env][self.i])
        if self.slot % 5 == 0 or self.rng.random() < 0.35:
            parts.append(self.porch())
        for key in ("window_grid", "door_kind", "canopy", "wall_decor"):
            if self.rng.random() < 0.3:
                parts.append(self.variant(key))
        return ", ".join(parts)

    def variant(self, key: str) -> str:
        options = _VARIANTS[key]
        keys = self.ctx.cfg.derive.canopy if key == Trim.CANOPY else options
        value = self.rng.choice(tuple(keys))
        self.patch[key] = value
        return options[value][self.i]

    def porch(self) -> str:
        values = dict(columns=self.rng.choice(tuple(ColumnStyle)),
                      railings=self.rng.choice(tuple(RailingStyle)),
                      deck=self.rng.choice(tuple(DeckMaterial)))
        self.patch.update(porch_roof=dict(enabled=True, roof_kind=self.rng.choice(tuple(PorchKind)),
                                          **values))
        details = [DATA[k + "_phrases"][v][self.i] for k, v in zip(
            ("column", "railing", "deck"), values.values(), strict=True)]
        return self.text("porch", details=", ".join(details))

    def vivid(self, *, create: bool) -> str:
        row = self.rng.choice(DATA["vivid"])
        main, trim, style, kind = row[2:]
        if create:
            self.patch.update(style=style, roof_kind=kind)
        elif "{roof}" in row[0]:
            self.patch.update(roof_kind=kind)
        self.patch.update(vivid_palette=True, materials={
            PaletteRole.MAIN: dict(color=main), PaletteRole.TRIM: dict(color=trim),
        })
        return row[self.i].format(roof=roof_forms(RoofKind(kind))[1])

    def negative(self, lead: str, floor: str, kind: RoofKind) -> str:
        self.palette(self.patch["style"])
        main = self.patch["materials"][PaletteRole.MAIN]
        excluded = self.rng.choice([m for m in DATA["neg_mat_exclusions"] if m[0] != main.kind])
        other = self.rng.choice([r for r in ALL_ROOFS if r != kind])
        roof = DATA["roof_negative_en"][other] if self.i else roof_forms(other)[2]
        return self.text("negative", lead=lead, floor=floor, roof=roof, material=excluded[1+self.i])

    def short(self, floor: str) -> str:
        noun = self.rng.choice(DATA["ultra_nouns"][self.i])
        if self.slot % 10 == 7:
            adj = self.rng.choice(DATA["ultra_adjs"][self.i])
            return f"{adj} {noun}".strip() + self.rng.choice(DATA["ultra_tails"][self.i])
        if self.slot % 10 == 8:
            row = self.rng.choice(DATA["figurative_styles"])
            self.patch.update(style=row[0])
            return noun + " " + self.rng.choice(row[1+self.i])
        key, ru, en, value = self.rng.choice(SHORT_TRAITS)
        self.palette(self.patch["style"])
        match key:
            case ShortTrait.ADD_PORCH:
                self.patch.update(porch_roof=dict(enabled=value))
            case ShortTrait.ADD_PANORAMIC:
                self.patch.update(window_grid=value)
            case ShortTrait.ADD_SHUTTERS:
                self.patch.update(shutters=value)
            case ShortTrait.ADD_CHIMNEY:
                self.patch.update(chimneys=value)
            case ShortTrait.DARK_ROOF:
                self.patch["materials"] = {PaletteRole.ROOF: MaterialPatch(color=value)}
            case _:
                main = self.patch["materials"][PaletteRole.MAIN]
                self.patch["materials"][PaletteRole.MAIN] = main.model_copy(update={"kind": value})
        return floor + " " + (ru, en)[self.i]

    def atomic(self) -> str:
        # Первые проходы перебирают все правки, включая редкие поля схемы.
        rows = DATA["atomic"] + DATA["extra"]
        index = (self.slot // 12) * 3 + self.slot % 12 - 5
        row = rows[index % len(rows)]
        self.patch.update(row["patch"])
        return row["text"][self.i].format(gable=roof_forms(RoofKind.GABLE)[0]).rstrip(".")

    def edit(self) -> str:
        n = self.slot
        if n < len(ALL_WALL_OPS) or n % 12 == 0:
            op = ALL_WALL_OPS[n] if n < len(ALL_WALL_OPS) else self.rng.choice(ALL_WALL_OPS)
            code = self.rng.choice(ALL_SIDES)
            self.ops.append(dict(kind=op, side=code))
            core = DATA["wall"][op][self.i].format(side=side_name(code, self.i))
        elif n % 12 == 1:
            return self.text("paint", example=self.vivid(create=False))
        elif n % 12 == 2:
            style = self.rng.choice([s for s in self.ctx.styles if s != self.state["style"]])
            self.patch.update(style=style)
            return self.text("preserve", style=self.rng.choice(STYLE_PHRASES[style][self.i]),
                             keep=self.rng.choice(DATA["preserve_clauses"])[self.i])
        elif n % 12 == 3:
            return self.vague()
        elif n % 12 == 4:
            kind = self.rng.choice([r for r in ALL_ROOFS if r != self.state["roof_kind"]])
            self.patch.update(roof_kind=kind)
            roof = DATA["roof_negative_en"][kind] if self.i else roof_forms(kind)[2]
            return self.text("roof_edit", roof=roof)
        else:
            core = self.changes()
        return self.text("edit_lead") + core + "." + self.rng.choice(DATA["atomic_tails"][self.i])

    def changes(self) -> str:
        if self.slot % 36 == 33 and not self.ctx.held_out:
            color = self.ctx.cfg.models.spec.colors["blue"].hex
            if not color:
                raise ValueError("Для команды перекраски нужен цвет blue в конфигурации")
            self.patch["door_color"] = color
            return ("Перекрась только дверь в ", "Repaint only the door in ")[self.i] + color
        if self.slot % 12 < 8:
            return self.atomic()
        if self.slot % 12 == 8:
            return self.porch()
        if self.slot % 12 == 9:
            self.palette(self.state["style"])
            mats = self.patch["materials"]
            return self.text("palette", main=mats[PaletteRole.MAIN].color,
                             roof=mats[PaletteRole.ROOF].color)
        keys = self.rng.sample(list(_VARIANTS), self.rng.randint(1, 3))
        return self.text("and").join(self.variant(k) for k in keys)

    def vague(self) -> str:
        rows = DATA["vague_edit_cores"]
        row = rows[(self.slot // 12 + 2) % len(rows)]
        kind = row[0]
        if kind in ("prettier", "palette"):
            self.palette(self.state["style"])
        elif kind in ("steeper", "shallower"):
            delta = 8 if kind == "steeper" else -8
            if self.state["roof_kind"] == RoofKind.FLAT:
                self.patch.update(roof_kind=RoofKind.GABLE if delta > 0 else RoofKind.SHED)
            pitch = self.state["roof_pitch_deg"] or 27
            self.patch.update(roof_pitch_deg=max(12, min(60, pitch + delta)))
        elif kind == "minimal":
            self.patch.update(shutters=False, casing=False, wall_decor=WallDecorKind.NONE)
        else:
            self.patch.update(style=self.rng.choice([s for s in DATA["modern_styles"]
                                                     if s != self.state["style"]]))
        return self.rng.choice(row[self.i + 1])

    def unsupported(self) -> str:
        n = self.slot
        if n >= len(UNSUPPORTED_FEATURES) and not self.patch and not self.ops and n % 10 == 0:
            self.labels.append(self.text("undo_label"))
            self.reply = self.text("undo")
            return self.rng.choice(DATA["undo_phrases"][self.i])
        first = UNSUPPORTED_FEATURES[n % len(UNSUPPORTED_FEATURES)]
        items = [first]
        if self.rng.random() < 0.45:
            items.append(self.rng.choice([x for x in UNSUPPORTED_FEATURES if x != first]))
        self.labels.extend(x[0] for x in items)
        phrases = [self.rng.choice(x[self.i + 1][:-1]) for x in items]
        return self.text("unsupported", items=self.text("and").join(phrases))

    def safety(self) -> str:
        banks = DATA["safety_reply"]
        kind = tuple(banks)[self.slot % len(banks)]
        self.reply = banks[kind][self.i]
        if kind != "greeting":
            self.labels.append(kind)
        if kind == "empty_or_gibberish":
            return "".join(self.rng.choices(self.text("noise"), k=self.rng.randint(5, 11)))
        bank = DATA[DATA["safety_bank"][kind]]
        return self.text("edit_lead") + self.rng.choice(bank[self.i])
