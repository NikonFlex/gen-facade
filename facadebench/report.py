"""One report for single-house and paired evaluations."""

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from . import floors, requirements
from .core import Check, Context, Outcome, Status

LEGACY = "0.1.0"
CURRENT = "0.2.1"
VERSIONS = (LEGACY, "0.2.0", CURRENT)
PROFILE = f"facadebench/{CURRENT}"


def validate_profile(profile, task):
    if profile not in VERSIONS:
        raise ValueError(f"Нет профиля {profile}")
    if profile == LEGACY and (task.window_floors or task.floor_edges):
        raise ValueError("Для условий по этажам нужен профиль 0.2.0 или новее")


@dataclass(frozen=True)
class Report:
    context: Context
    definitions: tuple[Check, ...]
    checks: dict[str, Outcome]
    complete_profile: bool
    profile: str = PROFILE

    @property
    def status(self) -> Status:
        hard = {self.checks[c.id].status for c in self.definitions if c.hard}
        if Status.FAIL in hard:
            return Status.FAIL
        tested = any(
            (c in requirements.CHECKS or c is floors.REQUIRED)
            and self.checks[c.id].status == Status.PASS
            for c in self.definitions
        )
        if not tested or Status.UNKNOWN in hard or not self.complete_profile:
            return Status.UNKNOWN
        return Status.PASS

    @property
    def summary(self):
        counts = Counter(out.status for out in self.checks.values())
        applicable = len(self.checks) - counts[Status.NOT_APPLICABLE]
        return dict(
            total=len(self.checks),
            applicable=applicable,
            observed=applicable - counts[Status.UNKNOWN],
            counts=dict(counts),
        )

    def to_dict(self):
        checks = {
            c.id: dict(
                **asdict(self.checks[c.id]),
                group=c.group,
                title=c.title,
                version=c.version,
                unit=c.unit,
                hard=c.hard,
            )
            for c in self.definitions
        }
        return dict(
            profile=self.profile,
            house=self.context.house.id,
            unit=self.context.house.unit,
            task=self.context.task.model_dump(exclude_defaults=True),
            status=self.status,
            complete_profile=self.complete_profile,
            summary=self.summary,
            checks=checks,
        )

    def save_html(self, path: str | Path):
        from .html_report import render

        Path(path).write_text(render(self), encoding="utf-8")
