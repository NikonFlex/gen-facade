from pydantic import model_validator

from genfacade.config.base import DOOR_FIELD, Section
from genfacade.config.baselines_cfg import Baselines
from genfacade.config.data_cfg import Data
from genfacade.config.derive_cfg import Derive
from genfacade.config.drawing_cfg import Drawing
from genfacade.config.export_cfg import DormerRules, IfcExport
from genfacade.config.library_cfg import Library
from genfacade.config.models_cfg import Models
from genfacade.config.plan_cfg import Checks, Guidelines, PlanConfig
from genfacade.config.sheet_cfg import Sheet
from genfacade.config.styles_cfg import StyleTable
from genfacade.config.synthetic_cfg import Synthetic
from genfacade.config.train_cfg import Metrics, Tokens, Train
from genfacade.config.viewer_cfg import Viewer
from genfacade.schema import (
    NONE_KIND,
    WindowGrid,
)


class Config(Section):
    library: Library
    sheet: Sheet
    viewer: Viewer
    drawing: Drawing
    plan: PlanConfig
    checks: Checks
    data: Data
    synthetic: Synthetic
    styles: StyleTable
    tokens: Tokens
    train: Train
    models: Models
    metrics: Metrics
    baselines: Baselines
    guidelines: Guidelines
    derive: Derive
    ifc: IfcExport
    dormer: DormerRules
    css: str

    @model_validator(mode="after")
    def _stub_kinds_in_library(self) -> "Config":
        """Вид материала стаба шага 1 — из [kinds] library.toml: опечатка — ошибка загрузки."""
        if unknown := self.models.spec.kinds() - set(self.library.kinds):
            raise ValueError(f"spec: видов нет в library.toml [kinds] — {sorted(unknown)}")
        return self

    @model_validator(mode="after")
    def _muntin_schemes_in_derive(self) -> "Config":
        """Схемы переплёта из WindowGrid — записи derive.toml: пропущенная схема — ошибка
        загрузки, а не KeyError при рисовании (gf#511)."""
        if missing := {g.value for g in WindowGrid} - set(self.derive.muntin):
            raise ValueError(f"derive.toml: нет схем переплёта — {sorted(missing)}")
        return self

    @model_validator(mode="after")
    def _styles_are_consistent(self) -> "Config":
        """Стили таблицы совпадают с `synthetic.spec.styles`, их материалы — в `library.toml`,
        а виды выводимых элементов — в `derive.toml` (gf#399)."""
        if set(self.styles.styles) != set(self.synthetic.spec.styles):
            raise ValueError(f"styles.toml: стили {sorted(self.styles.styles)} не совпадают "
                             f"с synthetic.spec.styles {sorted(self.synthetic.spec.styles)}")
        used_kinds = {k for s in self.styles.styles.values()
                      for ws in s.palette.values() for k in ws}
        if unknown := used_kinds - set(self.library.kinds):
            raise ValueError(f"styles.toml: видов нет в library.toml [kinds] — {sorted(unknown)}")
        bad_trim = {f"{st}.{n}": missing for st, rule in self.styles.styles.items()
                    for n, w in rule.trim
                    if (missing := [k for k in w if k not in self.derive.kinds(n)
                                    and not (k == NONE_KIND and n != DOOR_FIELD)])}
        if bad_trim:
            raise ValueError(f"styles.toml: видов нет в derive.toml — {bad_trim}")
        return self

    @model_validator(mode="after")
    def _styles_have_environments(self) -> "Config":
        """У каждого стиля есть окружение 3D-презентации, и оно есть в [house3d.environments]
        (gf#560): пропуск или опечатка — ошибка загрузки, а не дом в чужом биоме."""
        envs = self.drawing.house3d.environments
        missing = {name: rule.environment or None for name, rule in self.styles.styles.items()
                   if rule.environment not in envs}
        if missing:
            raise ValueError(f"styles.toml: окружения нет в drawing.toml [house3d.environments] — "
                             f"{missing}")
        return self

    @model_validator(mode="after")
    def _trim_kinds_in_derive(self) -> "Config":
        """Виды выводимых элементов в отделках, весах синтетики и ручной разметке — записи
        derive.toml, слова вида в тексте — тоже: опечатка — ошибка загрузки (gf#318)."""
        houses = {f"отделка {n}": f.trim for n, f in self.models.spec.finish.items()}
        houses |= {"trim_default": self.models.spec.trim_default,
                   "manual": self.data.manual.trim}
        bad = {n: u for n, t in houses.items() if (u := self.derive.unknown(t))}
        weights = self.synthetic.facade.trim
        bad |= {f"вес {n}": missing for n, w in weights
                if (missing := [k for k in w if k not in self.derive.kinds(n)
                                and not (k == NONE_KIND and n != DOOR_FIELD)])}
        words = self.models.spec.kind_words
        bad |= {f"слова {n}": missing for n, kw in words.items()
                if (missing := [k for k in kw if k not in self.derive.kinds(n)])}
        if bad:
            raise ValueError(f"виды, которых нет в config/derive.toml: {bad}")
        return self
