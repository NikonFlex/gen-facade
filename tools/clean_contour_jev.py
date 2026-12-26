"""Двухступенчатый прогон чистого контура: Jev-префильтр, сильная модель — по эскалациям.

    python3 tools/clean_contour_jev.py [--base REF [--paths PATH ...] | --area PATH ...] \\
        [--clean-threshold P] [--list-candidates | --max-requests N]
    python3 tools/clean_contour_jev.py --selftest

Первый шаг — машинный поиск признаков карточек clean-contour по диффу или области и оценка
каждого кандидата моделью jev-latest через `bb jev exam --format json`. Кандидат с вердиктом
clean и p_clean >= порога отсеивается. Dirty, unclear, clean ниже порога и отказы Jev уходят
сильной модели или человеку. Второй шаг — проверка только списка эскалаций.

Карточки не копируются: текст читается из `.agents/skills/clean-contour-check/SKILL.md`,
каноничные копии `docs/clean-contour.md` и навыка остаются без правок.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.script_common import ROOT, git_env, output, ranges, report  # noqa: E402

SKILL = Path(".agents/skills/clean-contour-check/SKILL.md")
DEFAULT_THRESHOLD = 0.85
CONTEXT_BEFORE = 15
CONTEXT_AFTER = 25
DEFAULT_TIMEOUT = 120.0
MAX_FILE_BYTES = 1_000_000
MAX_USE_SITES = 40
CARD_HEADING = re.compile(r"^## (C\d+)\. ", re.M)
QUOTED = re.compile(r"[\"']([^\"'\n]+)[\"']")
STATE_VALUE = re.compile(r"(?:=\s*[\"'][a-z_]+[\"']|\breturn\s+[\"'][a-z_]+[\"'])")
WRITE_CALL = re.compile(r"\.commit\(|\.add\(|insert\(|\.update\(|\bUPDATE\b")
EXTERNAL_CALL = re.compile(
    r"\b(?:requests|httpx|client|enqueue|queue|await|subprocess|threading|Thread|worker|"
    r"openai|anthropic)\b"
)
DECLARATION = re.compile(
    r"^(?:class\s+(\w+)|([A-Z][A-Z0-9_]{2,})\s*=\s*(?:frozenset|set|tuple|Literal|\{))",
    re.M,
)
GENERATED_MARKER = re.compile(r"Сгенерировано|AUTO-GENERATED|Generated automatically", re.I)
DECLARATIVE_BASES = re.compile(
    r"\(\s*(?:[^)]*\b)?(?:BaseModel|TypedDict|Protocol|Enum|StrEnum|IntEnum|Exception|Error)\b"
)
CLEAN = "clean"
VERDICTS = ("dirty", CLEAN, "unclear")
PROBABILITY_KEYS = ("p_dirty", "p_clean", "p_unclear")
SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
MIN_WAIVER_REASON = 15
LEADING_DOT_SLASH = re.compile(r"^(?:\./)+")
STRONG_ONLY_CARDS = frozenset({"C29"})
STRONG_ONLY_REASON = "нужна сильная модель (экзамен не пройден)"

#: Признаки из строк **Search:** карточек; вопросы и «Dirty if» решает Jev по тексту карточки.
CARD_SEARCH: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "C1": (
        ("состояние из событий", re.compile(r"\b(?:any|some)\([^)]*\.type\s*(?:==|===)")),
        ("перебор событий", re.compile(r"\bfor\s+\w+\s+in\s+\w*(?:events|log)\b")),
        ("функция состояния из событий", re.compile(r"\bdef\s+\w*(?:from_events|state_from)\w*\(")),
    ),
    "C2": (
        (
            "пустая выборка как состояние",
            re.compile(r"\bif\s+not\s+(?:rows|row|result|results|found)\b"),
        ),
        ("first() is None", re.compile(r"\.first\(\)\s+is\s+None")),
        ("count() == 0", re.compile(r"\bcount\(\)\s*==\s*0")),
        ("len(...) == 0", re.compile(r"\blen\([^)]*\)\s*==\s*0")),
        ("if ... is None", re.compile(r"\bif\s+\w+\s+is\s+None\s*:")),
    ),
    "C3": (
        ("состояние соседа", re.compile(r"\bif\s+\w+\.(?:status|state)\s*(?:==|!=)")),
        (
            "условный статус",
            re.compile(r"\breturn\s+[\"'][a-z_]+[\"']\s+if\s+\w+\.(?:status|state)"),
        ),
    ),
    "C4": (
        (
            "присваивание состояния",
            re.compile(r"\.(?:status|state|stage|phase|outcome|processing_status)\s*=(?!=)"),
        ),
        ("values(status=...)", re.compile(r"\bupdate\([^)]*\)\.values\([^)]*(?:status|state)\s*=")),
        ("SQL SET status", re.compile(r"\bSET\s+\w*(?:status|state)\w*\s*=", re.I)),
    ),
    "C5": (
        (
            "функция состояния",
            re.compile(r"\bdef\s+(\w*(?:status|state|ready|verdict|outcome)\w*)\s*\("),
        ),
    ),
    "C6": (
        ("решение по тексту ошибки", re.compile(r"\bin\s+str\((?:exc|e|err|error)\)")),
        ("префикс кода", re.compile(r"\.startswith\(\s*[\"'][a-z_]+[:.]")),
        ("includes(detail|message|error)", re.compile(r"\.includes\(\s*(?:detail|message|error)")),
        ("message.contains", re.compile(r"\bmessage\.contains\(")),
        ("strings.Contains(err.Error())", re.compile(r"strings\.Contains\(err\.Error\(\)")),
    ),
    "C7": (
        (
            "вид по метке или единице",
            re.compile(r"\b(?:sizeUnit|unit|label|kind|role)\s*(?:===|==)\s*[\"']"),
        ),
        ("префикс id", re.compile(r"\.startswith\(\s*[\"'][a-z_]+:")),
        ("columns.index", re.compile(r"\bcolumns\.index\(")),
        ('id.includes(" ")', re.compile(r"\.includes\(\s*[\"']\s[\"']\s*\)")),
        ("packageId == null", re.compile(r"\bpackageId\s*==\s*null")),
    ),
    "C8": (
        ("отрицание вида", re.compile(r"\bnot\s+is_\w+")),
        ("!isKind", re.compile(r"!\s*is[A-Z]\w*")),
        ('!== "kind"', re.compile(r"!==\s*[\"'][a-z_]+[\"']")),
        ("!= Kind.", re.compile(r"!=\s*Kind\.")),
    ),
    "C9": (
        ("набор литералов", re.compile(r"\b(?:set|frozenset|tuple)\(\s*[\[{]")),
        ("Literal[...]", re.compile(r"\bLiteral\[[^\]]+\]")),
        ("new Set([", re.compile(r"new Set\(\[")),
        (
            "объединение трёх строк",
            re.compile(r"[\"'][\w-]+[\"']\s*\|\s*[\"'][\w-]+[\"']\s*\|\s*[\"'][\w-]+[\"']"),
        ),
    ),
    "C10": (
        ("первая ошибка валит целое", re.compile(r"\bfor\s+\w+\s+in\s+[\w.]+\s*:")),
        ("общий статус failed", re.compile(r"\bstatus\s*=\s*[\"']failed[\"']")),
        ("Promise.all", re.compile(r"\bPromise\.all\(")),
    ),
    "C11": (
        (
            "литерал ожидания",
            re.compile(r"[\"'](?:pending|processing|generating|queued|running|syncing)[\"']", re.I),
        ),
        (
            "DEFAULT ожидания",
            re.compile(r"DEFAULT\s+['\"](?:PENDING|PROCESSING|RUNNING)['\"]", re.I),
        ),
    ),
    "C12": (
        (
            "состояние экрана в useState",
            re.compile(
                r"\buseState\(\s*[\"']?(?:status|state|phase|stage|mode|ready|pending|step)"
            ),
        ),
        (
            "сеттер состояния экрана",
            re.compile(r"\bset(?:Status|State|Phase|Stage|Mode|Ready|Pending|Step)\("),
        ),
        ("состояние по часам браузера", re.compile(r"\bDate\.now\(\)")),
    ),
    "C13": (
        ("ответ пишет в поля", re.compile(r"\.then\(")),
        ("prefill из ответа", re.compile(r"\bprefill\b")),
        ("onSuccess меняет поля", re.compile(r"\bonSuccess\b")),
    ),
    "C14": (
        ("GET с записью", re.compile(r"@(?:router|app)\.get\([^)]*\)")),
        ("list-обработчик", re.compile(r"\bdef\s+list_\w+\(")),
    ),
    "C15": (
        ("общий перехват исключений", re.compile(r"\bexcept\s+Exception\b")),
        ("текст вместо кода", re.compile(r"\bdetail\s*=\s*str\(")),
        ("catch без кода", re.compile(r"\.catch\(\s*\(\s*\)\s*=>")),
        ("Record<string", re.compile(r"\bRecord<\s*string")),
        ("код ошибки из литерала", re.compile(r"\bt\(\s*[`\"']error\.")),
    ),
    "C16": (
        (
            "функция записи состояния",
            re.compile(r"\bdef\s+(?:set_\w*_status|transition_\w*|mark_\w*|apply_\w*)\s*\("),
        ),
        ("ветка по status с присваиванием", re.compile(r"^\s*if\s+.*status\s*==[^:]*:", re.M)),
        ("UPDATE status WHERE status", re.compile(r"UPDATE\s+.*SET\s+status\s*=.*WHERE\s+status")),
        ("метод записи состояния", re.compile(r"\b(?:setStatus|transitionTo|markPaid)\b")),
    ),
    "C17": (
        (
            "клиентское право на действие",
            re.compile(r"\b(?:canCancel|canEdit|canRetry|isEditable|showRetry)\b"),
        ),
        ("disabled по статусу", re.compile(r"disabled=\{[^}]*status")),
        ("сравнение status === literal", re.compile(r"\bstatus\s*===\s*[\"']")),
        ("лимит или дедлайн на клиенте", re.compile(r"(?:Date\.now\(\)|attempts)\s*<")),
    ),
    "C18": (
        (
            "прямой вызов драйвера БД/почты",
            re.compile(
                r"\b(?:db|conn|cursor|session|tx)\."
                r"(?:execute|executemany|executescript|add|commit)\("
                r"|\bsqlite3\.connect\(|\bSMTP(?:_SSL)?\("
            ),
        ),
        ("SQL-строка в логике", re.compile(r"\"(?:SELECT|INSERT INTO|UPDATE|DELETE FROM)\b")),
    ),
    "C20": (
        (
            "сырой ключ конфига/payload",
            re.compile(
                r"(?i)\b(?:settings|config|cfg|payload|body|raw|reply|response)"
                r"(?:\.get\(\s*[\"'][a-zA-Z0-9_-]+[\"']|\[\s*[\"'][a-zA-Z0-9_-]+[\"']\s*\])"
            ),
        ),
        ("чтение нетипизированного JSON", re.compile(r"\b(?:json\.loads?|JSON\.parse)\(")),
    ),
    "C21": (
        (
            "артефакт как источник состояния",
            re.compile(
                r"\b(?:audio_path|audio_url|file_path|result_url|output_path|"
                r"download_url|completed_at|generated_at|finished_at)\b"
            ),
        ),
        (
            "вывод состояния из поля",
            re.compile(r"\b(?:resolve|compute|classify|derive)_\w*(?:state|status)\s*\("),
        ),
    ),
    "C22": (
        (
            "внешний вызов без таймаута",
            re.compile(
                r"\bsubprocess\.(?:run|call|check_output|check_call|Popen)\("
                r"|\b(?:requests|httpx)\.(?:get|post|put|patch|delete|request|stream)\("
                r"|\burllib\.request\.urlopen\(|\bsocket\.create_connection\("
            ),
        ),
        ("fetch/axios", re.compile(r"\b(?:fetch|axios\.(?:get|post|put|patch|delete))\(")),
    ),
    "C23": (
        (
            "побочный эффект в хуке ORM",
            re.compile(
                r"@event\.listens_for|@receiver\("
                r"|\b(?:after|before)_(?:insert|update|delete|commit)\b"
                r"|\b(?:post|pre)_(?:save|delete)\b"
            ),
        ),
        ("свойство @property", re.compile(r"@property\b")),
    ),
    "C24": (
        (
            "фоновая задача без контроля",
            re.compile(
                r"\b(?:asyncio|loop)\.create_task\(|\bthreading\.Thread\("
                r"|\b_thread\.start_new_thread\(|\bGlobalScope\.launch"
            ),
        ),
    ),
    "C25": (
        (
            "часы или ГСЧ внутри правила",
            re.compile(
                r"\bdatetime\.(?:now|utcnow)\(|\btime\.time\(|\buuid\.uuid4\("
                r"|\brandom\.(?:random|randint|randrange|choice|uniform|choices|sample)\("
                r"|\bMath\.random\("
            ),
        ),
    ),
    "C26": (
        (
            "чтение env в бизнес-логике",
            re.compile(r"\bos\.getenv\(|\bos\.environ\.get\(|\bos\.environ\[|\bprocess\.env\b"),
        ),
    ),
    "C27": (
        (
            "один код/текст на разные причины",
            re.compile(r"\bexcept\s+Exception\b[\s\S]{0,120}\braise\s+HTTPException\("),
        ),
        ("общий текст отказа", re.compile(r"\bfailure\.generic\b")),
    ),
    "C29": (
        (
            "тест инструмента без инструмента",
            re.compile(
                r"\b(?:assert_transition|transitionAllowed)\([^,]+,"
                r"|\bre\.search\(r?[\"'][^\"']+[\"']\s*,\s*[\"']"
                r"|\bexpect\(/[^/]+/\.test\([\"']"
            ),
        ),
    ),
}
PAIR_CARDS = ("C5", "C9")


class GitError(RuntimeError):
    """Команда git вернула ненулевой код."""


@dataclass(frozen=True)
class Match:
    path: str
    line: int
    card: str
    sign: str
    key: tuple[str, ...] | None = None
    extra: str = ""


@dataclass(frozen=True)
class Candidate:
    path: str
    line: int
    card: str
    sign: str
    fragment: str
    manual: str | None = None


@dataclass(frozen=True)
class Evaluation:
    verdict: str | None
    probabilities: dict[str, float]
    error: str | None = None


@dataclass(frozen=True)
class Row:
    candidate: Candidate
    evaluation: Evaluation | None
    reason: str | None = None


def git(root: Path, *args: str) -> str:
    try:
        return output(root, "git", *args)
    except subprocess.CalledProcessError as exc:
        message = (exc.stderr or "").strip()
        raise GitError(message or f"git {' '.join(args)}") from exc


def split_nul(text: str) -> list[str]:
    return [row for row in text.split("\0") if row]


def text_of(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def readable(path: Path) -> bool:
    """Только текущие текстовые файлы разумного размера: бинарники и гиганты не шлём в Jev."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return False
        with path.open("rb") as stream:
            return b"\0" not in stream.read(8192)
    except OSError:
        return False


def repo_root(start: Path) -> Path:
    try:
        return Path(git(start, "rev-parse", "--show-toplevel").strip())
    except GitError:
        return start


def default_base(root: Path) -> str:
    for ref in ("origin/main", "main"):
        try:
            return git(root, "merge-base", "HEAD", ref).strip()
        except GitError:
            continue
    return git(root, "rev-parse", "HEAD").strip()


def diff_scope(root: Path, base: str, filters: list[str]) -> dict[str, list[tuple[int, int]]]:
    tracked = split_nul(
        git(root, "diff", "--name-only", "--no-renames", "-z", base, "--", *filters)
    )
    untracked = set(
        split_nul(git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *filters))
    )
    scope: dict[str, list[tuple[int, int]]] = {}
    for path in sorted(set(tracked) | untracked):
        target = root / path
        if not readable(target):
            continue
        if path in untracked:
            text = text_of(target) or ""
            scope[path] = [(1, max(1, len(text.splitlines())))]
            continue
        hunks = ranges(
            git(
                root,
                "diff",
                "--unified=0",
                "--no-renames",
                "--no-ext-diff",
                "--no-color",
                base,
                "--",
                path,
            )
        )
        if hunks:
            scope[path] = hunks
    return scope


def area_scope(root: Path, area: list[str]) -> dict[str, list[tuple[int, int]]]:
    listed = split_nul(
        git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *area)
    )
    scope: dict[str, list[tuple[int, int]]] = {}
    for path in listed:
        target = root / path
        if not readable(target):
            continue
        text = text_of(target) or ""
        scope[path] = [(1, max(1, len(text.splitlines())))]
    return scope


def in_ranges(line: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= line <= end for start, end in spans)


def quoted(text: str) -> list[str]:
    return QUOTED.findall(text)


def confirm(card: str, lines: list[str], line: int, matched: str) -> bool:
    """Сужает шумные признаки по «Dirty if»: без подтверждения кандидат не нужен."""
    if card == "C2":
        return any(STATE_VALUE.search(row) for row in lines[line : line + 3])
    if card == "C9":
        return len(quoted("\n".join(lines[line - 1 : line + 3]))) >= 3
    if card == "C10" and matched.lstrip().startswith("for"):
        return "raise" in "\n".join(lines[line - 1 : line + 8])
    if card == "C11":
        return bool(EXTERNAL_CALL.search("\n".join(lines[max(0, line - 6) : line + 6])))
    if card == "C14":
        return bool(WRITE_CALL.search("\n".join(lines[line - 1 : line + 25])))
    return True


def match_key(
    card: str, lines: list[str], line: int, found: re.Match[str]
) -> tuple[str, ...] | None:
    if card == "C5":
        return (found.group(1).lower(),)
    if card == "C9":
        return tuple(sorted(set(quoted("\n".join(lines[line - 1 : line + 3])))))
    return None


def use_sites(root: Path, name: str) -> str | None:
    try:
        found = git(root, "grep", "-n", "-F", "--", name)
    except GitError:
        return None
    rows = [row for row in found.splitlines() if not row.startswith("tests/")][:MAX_USE_SITES]
    return "\n".join(rows) + "\n" if rows else None


def _is_declaration_clearly_used(
    path: str, line: int, name: str, decl_line: str, is_class: bool, sites: str
) -> bool:
    """Отсекает очевидный шум C14: живые декларативные модели и классы/константы с явным
    конструктором и внешним чтением вне модуля объявления (we#302)."""
    other_rows: list[tuple[str, str]] = []
    for row in sites.splitlines():
        parts = row.split(":", 2)
        if len(parts) < 3:
            continue
        row_path, row_no, row_text = parts
        if row_path == path and row_no == str(line):
            continue
        other_rows.append((row_path, row_text))
    if not other_rows:
        return False
    if is_class and DECLARATIVE_BASES.search(decl_line):
        return True
    has_external = any(row_path != path for row_path, _ in other_rows)
    if not is_class:
        return has_external
    ctor = re.compile(rf"\b{re.escape(name)}\s*\(")
    has_ctor = any(ctor.search(row_text) for _, row_text in other_rows)
    return has_external and has_ctor


def declaration_matches(
    root: Path, path: str, lines: list[str], spans: list[tuple[int, int]], text: str
) -> list[Match]:
    """C14: декларация и места использования — оба материала в одном фрагменте."""
    header = "\n".join(lines[:10])
    if GENERATED_MARKER.search(header):
        return []
    found = []
    for match in DECLARATION.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        if not in_ranges(line, spans):
            continue
        is_class = match.group(1) is not None
        name = match.group(1) or match.group(2)
        sites = use_sites(root, name)
        if sites is None:
            continue
        decl_line = lines[line - 1] if 1 <= line <= len(lines) else ""
        if _is_declaration_clearly_used(path, line, name, decl_line, is_class, sites):
            continue
        found.append(
            Match(
                path,
                line,
                "C14",
                "декларация и места использования",
                key=(name,),
                extra="\n\n# Use sites\n" + sites,
            )
        )
    return found


def scan(root: Path, scope: dict[str, list[tuple[int, int]]]) -> dict[str, list[Match]]:
    matches: dict[str, list[Match]] = {card: [] for card in CARD_SEARCH}
    for path, spans in scope.items():
        text = text_of(root / path)
        if text is None:
            continue
        lines = text.splitlines()
        for card, signs in CARD_SEARCH.items():
            for sign, pattern in signs:
                for found in pattern.finditer(text):
                    line = text.count("\n", 0, found.start()) + 1
                    if not in_ranges(line, spans) or not confirm(card, lines, line, found.group(0)):
                        continue
                    matches[card].append(
                        Match(
                            path,
                            line,
                            card,
                            sign,
                            key=match_key(card, lines, line, found),
                        )
                    )
        matches["C14"] += declaration_matches(root, path, lines, spans, text)
    return matches


def file_fragment(root: Path, path: str, line: int, extra: str = "") -> str:
    text = text_of(root / path) or ""
    lines = text.splitlines()
    start = max(1, line - CONTEXT_BEFORE)
    end = min(len(lines), line + CONTEXT_AFTER)
    body = "\n".join(f"{number:>5} | {lines[number - 1]}" for number in range(start, end + 1))
    return f"# Fragment\n`{path}:{line}`\n{body}\n{extra}"


def same_match(card: str, first: Match, second: Match) -> bool:
    if card == "C5":
        return bool(first.key) and first.key == second.key
    return len(set(first.key or ()) & set(second.key or ())) >= 2


def pair_matches(matches: list[Match], card: str) -> list[tuple[Match, Match | None]]:
    pairs: list[tuple[Match, Match | None]] = []
    used: set[int] = set()
    for index, first in enumerate(matches):
        if index in used:
            continue
        partner = next(
            (
                other
                for other in range(index + 1, len(matches))
                if other not in used and same_match(card, first, matches[other])
            ),
            None,
        )
        if partner is None:
            pairs.append((first, None))
            continue
        used.update((index, partner))
        pairs.append((first, matches[partner]))
    return pairs


def dedupe(candidates: list[Candidate]) -> list[Candidate]:
    seen: set[tuple[str, int, str]] = set()
    unique = []
    for candidate in candidates:
        key = (candidate.path, candidate.line, candidate.card)
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def card_number(card: str) -> int:
    digits = re.search(r"\d+", card)
    return int(digits.group(0)) if digits else 999


def candidates_from(root: Path, matches: dict[str, list[Match]]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for card in PAIR_CARDS:
        for first, second in pair_matches(matches[card], card):
            fragment = file_fragment(root, first.path, first.line)
            manual = "нет пары для карточки"
            if second is not None:
                fragment += file_fragment(root, second.path, second.line)
                manual = None
            candidates.append(Candidate(first.path, first.line, card, first.sign, fragment, manual))
    for card, found in matches.items():
        if card in PAIR_CARDS:
            continue
        for match in found:
            manual = STRONG_ONLY_REASON if card in STRONG_ONLY_CARDS else None
            candidates.append(
                Candidate(
                    match.path,
                    match.line,
                    card,
                    match.sign,
                    file_fragment(root, match.path, match.line, match.extra),
                    manual,
                )
            )
    return sorted(
        dedupe(candidates), key=lambda item: (item.path, item.line, card_number(item.card))
    )


def card_blocks(root: Path) -> dict[str, str]:
    text = text_of(root / SKILL) or ""
    positions = list(CARD_HEADING.finditer(text))
    blocks = {}
    for index, match in enumerate(positions):
        end = positions[index + 1].start() if index + 1 < len(positions) else len(text)
        blocks[match.group(1)] = text[match.start() : end].rstrip()
    return blocks


def parse_answer(stdout: str) -> Evaluation:
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return Evaluation(None, {}, "невалидный JSON")
    if not isinstance(data, dict) or data.get("verdict") not in VERDICTS:
        return Evaluation(None, {}, "невалидный ответ")
    values = [data.get(key) for key in PROBABILITY_KEYS]
    valid = all(
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and 0 <= value <= 1
        for value in values
    )
    if not valid:
        return Evaluation(None, {}, "невалидный ответ")
    return Evaluation(
        data["verdict"],
        {"dirty": float(values[0]), "clean": float(values[1]), "unclear": float(values[2])},
    )


def call_cli(
    argv: list[str], payload: str | None, timeout: float
) -> tuple[str, subprocess.CompletedProcess | None]:
    try:
        done = subprocess.run(  # noqa: S603 — argv задан флагами CLI
            argv,
            input=payload,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=git_env(),
        )
    except subprocess.TimeoutExpired:
        return "таймаут", None
    except OSError as exc:
        return f"CLI недоступен: {exc.strerror or exc}", None
    return "", done


def ask_jev(prompt: str, command: str, timeout: float) -> Evaluation:
    """Один запрос, без повторов: таймаут и лимит задаёт вызывающий.

    Промпт идёт через `--promptB64-stdin`; bb CLI старше SDK не переписывает этот флаг и
    отвечает подсказкой — тогда значение передаётся флагом, второй запрос не делается.
    """
    encoded = base64.b64encode(prompt.encode("utf-8")).decode("ascii")
    base = [*shlex.split(command), "jev", "exam"]
    error, done = call_cli([*base, "--promptB64-stdin", "--format", "json"], encoded, timeout)
    if error or done is None:
        return Evaluation(None, {}, error or "отказ CLI")
    if done.returncode and "rewrites it" in done.stderr:
        error, done = call_cli([*base, "--promptB64", encoded, "--format", "json"], "", timeout)
        if error or done is None:
            return Evaluation(None, {}, error or "отказ CLI")
    if done.returncode:
        return Evaluation(None, {}, "отказ CLI")
    return parse_answer(done.stdout)


def is_discarded(evaluation: Evaluation, threshold: float) -> bool:
    return evaluation.verdict == CLEAN and evaluation.probabilities["clean"] >= threshold


def rows_for(
    root: Path, candidates: list[Candidate], blocks: dict[str, str], args: argparse.Namespace
) -> list[Row]:
    budget = math.inf if args.max_requests is None else args.max_requests
    rows = []
    for candidate in candidates:
        if candidate.manual:
            rows.append(Row(candidate, None, candidate.manual))
            continue
        if budget <= 0:
            rows.append(Row(candidate, None, "лимит запросов"))
            continue
        budget -= 1
        prompt = f"{blocks.get(candidate.card, '')}\n\n{candidate.fragment}"
        rows.append(Row(candidate, ask_jev(prompt, args.bb_command, args.timeout)))
    return rows


def where(candidate: Candidate) -> str:
    return f"{candidate.path}:{candidate.line}"


def format_row(row: Row) -> str:
    if row.evaluation is None:
        return (
            f"{where(row.candidate)} | {row.candidate.card} | вручную ({row.reason}) | оценки нет"
        )
    if row.evaluation.error:
        return (
            f"{where(row.candidate)} | {row.candidate.card} | "
            f"ошибка: {row.evaluation.error} | оценки нет"
        )
    probabilities = row.evaluation.probabilities
    numbers = " ".join(
        f"{key}={probabilities[name]}"
        for key, name in zip(
            PROBABILITY_KEYS,
            ("dirty", "clean", "unclear"),
            strict=True,
        )
    )
    return f"{where(row.candidate)} | {row.candidate.card} | {row.evaluation.verdict} | {numbers}"


def show_candidates(candidates: list[Candidate], *, as_json: bool = False) -> int:
    if as_json:
        print(
            json.dumps(
                {
                    "candidates": [candidate_json(candidate) for candidate in candidates],
                    "counts": {
                        "candidates": len(candidates),
                        "discarded": 0,
                        "escalated": 0,
                        "manual": sum(1 for candidate in candidates if candidate.manual),
                        "measured": 0,
                        "unmeasured": len(candidates),
                    },
                },
                ensure_ascii=False,
            )
        )
        return 0
    for candidate in candidates:
        suffix = f" | вручную ({candidate.manual})" if candidate.manual else ""
        print(f"{where(candidate)} | {candidate.card} | {candidate.sign}{suffix}")
    ready = sum(1 for candidate in candidates if not candidate.manual)
    print(
        f"кандидатов: {len(candidates)} / вызовов Jev: {ready} / вручную: {len(candidates) - ready}"
    )
    return 0


def candidate_json(candidate: Candidate) -> dict:
    return {
        "file": candidate.path,
        "line": candidate.line,
        "card": candidate.card,
        "sign": candidate.sign,
        "manual": candidate.manual,
    }


def row_json(row: Row) -> dict:
    evaluation = row.evaluation
    return {
        "file": row.candidate.path,
        "line": row.candidate.line,
        "card": row.candidate.card,
        "sign": row.candidate.sign,
        "verdict": evaluation.verdict if evaluation else None,
        "probabilities": evaluation.probabilities if evaluation else {},
        "reason": row.reason or (evaluation.error if evaluation else None),
    }


def _is_measured(row: Row) -> bool:
    return row.evaluation is not None and row.evaluation.error is None


def build_counts(
    candidates: list[Candidate], rows: list[Row], discarded: list[Row], escalated: list[Row]
) -> dict[str, int]:
    return {
        "candidates": len(candidates),
        "discarded": len(discarded),
        "escalated": len(escalated),
        "manual": sum(1 for candidate in candidates if candidate.manual),
        "measured": sum(1 for row in rows if _is_measured(row)),
        "unmeasured": sum(1 for row in rows if not _is_measured(row)),
    }


def _candidate_key_path(path: str) -> str:
    return LEADING_DOT_SLASH.sub("", path)


def _norm_waiver_path(path: str) -> str | None:
    if "\\" in path:
        return None
    posix = LEADING_DOT_SLASH.sub("", path)
    has_drive = len(posix) >= 2 and posix[1] == ":"
    parts = posix.split("/")
    invalid = not posix or posix.startswith("/") or has_drive
    if invalid or any(part in {"", ".", ".."} for part in parts):
        return None
    return posix


def _waiver_entry_key(entry: object) -> tuple[tuple[str, int, str] | None, str | None]:
    if not isinstance(entry, dict):
        return None, "запись waiver должна быть объектом"
    path = entry.get("path")
    line = entry.get("line")
    card = entry.get("card")
    reason = entry.get("reason")
    norm = _norm_waiver_path(path) if isinstance(path, str) else None
    if not isinstance(path, str) or not path.strip() or norm is None:
        return None, "waiver: невалидное поле path"
    if type(line) is not int or line < 1:
        return None, "waiver: невалидное поле line"
    if not isinstance(card, str) or not card.strip():
        return None, "waiver: невалидное поле card"
    if entry.get("verdict") != CLEAN:
        return None, f"waiver {path}:{line} {card}: verdict должен быть {CLEAN!r}"
    if not isinstance(reason, str) or len(reason.strip()) < MIN_WAIVER_REASON:
        return None, f"waiver {path}:{line} {card}: причина короче {MIN_WAIVER_REASON} символов"
    return (norm, line, card), None


def load_waivers(path: Path, head_sha: str) -> tuple[set[tuple[str, int, str]], list[str]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return set(), [f"waiver-файл не прочитан: {exc}"]
    if not isinstance(doc, dict):
        return set(), ["waiver-файл должен быть JSON-объектом"]
    errors: list[str] = []
    sha = doc.get("head_sha")
    if not isinstance(sha, str) or not SHA1_RE.fullmatch(sha) or sha != head_sha:
        errors.append("waiver: head_sha отсутствует, невалиден или не совпадает с HEAD")
    reviewer = doc.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip():
        errors.append("waiver: отсутствует reviewer")
    entries = doc.get("waivers")
    if not isinstance(entries, list):
        return set(), [*errors, "waiver: поле waivers должно быть списком"]
    covered: set[tuple[str, int, str]] = set()
    for entry in entries:
        key, err = _waiver_entry_key(entry)
        if err is not None:
            errors.append(err)
        elif key is not None:
            covered.add(key)
    return covered, errors


def _strict_exit(root: Path, escalated: list[Row], args: argparse.Namespace) -> int:
    if not args.strict and args.waiver_file is None:
        return 0
    covered: set[tuple[str, int, str]] = set()
    if args.waiver_file is not None:
        head_sha = git(root, "rev-parse", "HEAD").strip()
        covered, errors = load_waivers(args.waiver_file, head_sha)
        if errors:
            for err in errors:
                print(err, file=sys.stderr)
            return 1
    if not args.strict:
        return 0
    uncovered = [
        row
        for row in escalated
        if (_candidate_key_path(row.candidate.path), row.candidate.line, row.candidate.card)
        not in covered
    ]
    return 1 if uncovered else 0


def report_json(
    candidates: list[Candidate], discarded: list[Row], escalated: list[Row], counts: dict[str, int]
) -> None:
    print(
        json.dumps(
            {
                "candidates": [candidate_json(candidate) for candidate in candidates],
                "discarded": [row_json(row) for row in discarded],
                "escalated": [row_json(row) for row in escalated],
                "counts": counts,
            },
            ensure_ascii=False,
        )
    )


def scope_of(root: Path, args: argparse.Namespace) -> dict[str, list[tuple[int, int]]]:
    if args.area:
        return area_scope(root, args.area)
    base = args.base or default_base(root)
    resolved = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    return diff_scope(root, resolved, args.paths or [])


def print_text_report(
    rows: list[Row], escalated: list[Row], counts: dict[str, int], clean_threshold: float
) -> None:
    for row in escalated:
        print(format_row(row))
    if not rows:
        print("кандидатов нет — Jev не вызывался")
    print(f"порог: p_clean >= {clean_threshold}")
    print(
        f"кандидатов: {counts['candidates']} / отсеяно: {counts['discarded']} / "
        f"осталось: {counts['escalated']}"
    )
    print(
        f"measured: {counts['measured']} / unmeasured: {counts['unmeasured']} / "
        f"manual: {counts['manual']} / escalated: {counts['escalated']}"
    )


def run(root: Path, args: argparse.Namespace) -> int:
    blocks = card_blocks(root)
    notices = sys.stderr if args.json_output else sys.stdout
    for card in sorted(set(blocks) - set(CARD_SEARCH), key=card_number):
        print(
            f"карточка {card}: машинных признаков нет — материал на ручную проверку",
            file=notices,
        )
    candidates = candidates_from(root, scan(root, scope_of(root, args)))
    if args.list_candidates:
        show_candidates(candidates, as_json=args.json_output)
        pending = [Row(item, None, item.manual or "не измерено") for item in candidates]
        return _strict_exit(root, pending, args)
    rows = rows_for(root, candidates, blocks, args)
    discarded = [
        row for row in rows if row.evaluation and is_discarded(row.evaluation, args.clean_threshold)
    ]
    escalated = [
        row
        for row in rows
        if not (row.evaluation and is_discarded(row.evaluation, args.clean_threshold))
    ]
    counts = build_counts(candidates, rows, discarded, escalated)
    if args.json_output:
        report_json(candidates, discarded, escalated, counts)
    else:
        print_text_report(rows, escalated, counts, args.clean_threshold)
    return _strict_exit(root, escalated, args)


def threshold(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("нужно число от 0 до 1") from None
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise argparse.ArgumentTypeError("порог — конечное число от 0 до 1")
    return number


def requests(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("нужно целое число") from None
    if number < 0:
        raise argparse.ArgumentTypeError("лимит запросов не может быть отрицательным")
    return number


def _add_scope_args(argument: argparse.ArgumentParser) -> None:
    scope = argument.add_mutually_exclusive_group()
    scope.add_argument(
        "--base",
        metavar="REF",
        help="с чем сравнивать дифф (по умолчанию merge-base HEAD и origin/main)",
    )
    scope.add_argument(
        "--area", nargs="+", metavar="PATH", help="сканировать файлы или каталоги целиком"
    )
    argument.add_argument("--paths", nargs="+", metavar="PATH", help="сузить дифф до этих путей")


def _add_mode_args(argument: argparse.ArgumentParser) -> None:
    mode = argument.add_mutually_exclusive_group()
    mode.add_argument(
        "--list-candidates", action="store_true", help="показать кандидатов без вызовов Jev"
    )
    mode.add_argument(
        "--max-requests", type=requests, metavar="N", help="бюджет оплачиваемых запросов"
    )
    argument.add_argument(
        "--json", dest="json_output", action="store_true",
        help="машинный JSON вместо строк отчёта (для ночной автоматизации)",
    )
    argument.add_argument(
        "--strict", action="store_true",
        help="вернуть 1 при любом незакрытом dirty, unclear, manual, ошибке или лимите Jev",
    )
    argument.add_argument(
        "--waiver-file", type=Path, metavar="PATH",
        help="JSON-файл подписанного разбора незакрытых эскалаций для режима --strict",
    )


def _add_run_args(argument: argparse.ArgumentParser) -> None:
    argument.add_argument(
        "--clean-threshold",
        type=threshold,
        default=DEFAULT_THRESHOLD,
        metavar="P",
        help=f"отсеивать clean при p_clean >= P (по умолчанию {DEFAULT_THRESHOLD})",
    )
    argument.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        metavar="SECONDS",
        help=f"таймаут одного вызова CLI (по умолчанию {DEFAULT_TIMEOUT:g} с)",
    )
    argument.add_argument(
        "--bb-command",
        default="bb",
        metavar="COMMAND",
        help="команда bb (для самопроверки и другой установки)",
    )
    argument.add_argument(
        "--selftest", action="store_true", help="офлайн-проверка с мок-CLI без сети"
    )


def parser() -> argparse.ArgumentParser:
    argument = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _add_scope_args(argument)
    _add_mode_args(argument)
    _add_run_args(argument)
    return argument


def main() -> int:
    argument = parser()
    args = argument.parse_args()
    if args.selftest:
        return selftest()
    if args.area and args.paths:
        argument.error("--paths работает только с --base")
    if args.timeout <= 0 or not math.isfinite(args.timeout):
        argument.error("--timeout — положительное число секунд")
    try:
        return run(repo_root(Path.cwd()), args)
    except GitError as exc:
        print(f"git: {exc}", file=sys.stderr)
        return 2


# ---------------------------------------------------------------- самопроверка

MOCK = """#!/usr/bin/env python3
import base64, json, os, sys, time
calls = os.environ.get("MOCK_CALLS")
if calls:
    with open(calls, "a", encoding="utf-8") as stream:
        stream.write("1\\n")
assert sys.argv[1:3] == ["jev", "exam"], sys.argv
assert "--promptB64-stdin" in sys.argv and "json" in sys.argv
prompt = base64.b64decode(sys.stdin.read().strip()).decode("utf-8")
card = prompt.split("## ", 1)[1].split(".", 1)[0]
answers = {
    "C1": {"verdict": "dirty", "p_dirty": 0.99, "p_clean": 0.005, "p_unclear": 0.005},
    "C3": {"verdict": "dirty", "p_dirty": 0.9, "p_clean": 0.05, "p_unclear": 0.05},
    "C4": {"verdict": "clean", "p_dirty": 0.05, "p_clean": 0.85, "p_unclear": 0.1},
    "C6": {"verdict": "clean", "p_dirty": 0.1, "p_clean": 0.8499, "p_unclear": 0.0501},
    "C7": {"verdict": "unclear", "p_dirty": 0.3, "p_clean": 0.3, "p_unclear": 0.4},
}
if card == "C2":
    print("not json")
    sys.exit(0)
if card == "C8":
    sys.exit(3)
if card == "C3" and os.environ.get("MOCK_SLEEP"):
    time.sleep(5)
print(json.dumps(answers.get(card, {
    "verdict": "clean", "p_dirty": 0.1, "p_clean": 0.7, "p_unclear": 0.2,
})))
"""

MOCK_OLD = """#!/usr/bin/env python3
import base64, json, sys
if "--promptB64-stdin" in sys.argv:
    print("--promptB64-stdin is read by the bb CLI, which rewrites it to --promptB64 <value> "
          "before this command runs", file=sys.stderr)
    sys.exit(1)
encoded = sys.argv[sys.argv.index("--promptB64") + 1]
card = base64.b64decode(encoded).decode("utf-8").split("## ", 1)[1].split(".", 1)[0]
print(json.dumps({"verdict": "dirty", "p_dirty": 0.9, "p_clean": 0.05, "p_unclear": 0.05}))
"""

CASES = """def attempt_finished(events):
    return any(e.type == "done" for e in events)
version.processing_status = "ready"
if "timeout" in str(exc).lower():
    code = "provider_timeout"
if not rows:
    state = "empty"
is_pallet = order.sizeUnit == "pallets"
if not is_pallet:
    build_parcel_route(order)
def decide(bp, job):
    return "failed" if job.status == "failed" else "generating"
"""


def write_files(root: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def commit(root: Path, message: str) -> None:
    git(root, "add", "-A")
    git(
        root,
        "-c",
        "user.email=selftest@example.com",
        "-c",
        "user.name=selftest",
        "commit",
        "-m",
        message,
    )


def temp_repo(parent: Path, name: str, files: dict[str, str]) -> Path:
    root = parent / name
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    skill = ROOT / SKILL
    if skill.is_file():
        target = root / SKILL
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(skill.read_text(encoding="utf-8"), encoding="utf-8")
    write_files(root, files)
    commit(root, "base")
    return root


def execute(
    root: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603 — самопроверка своей же команды
        [sys.executable, str(Path(__file__).resolve()), *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env={**git_env(), "PYTHONPATH": str(ROOT), **(env or {})},
    )


def run_tool(root: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, str]:
    done = execute(root, *args, env=env)
    return done.returncode, done.stdout + done.stderr


def scope_repo(parent: Path) -> Path:
    context = "\n".join(f"row {number}" for number in range(1, 61)) + "\n"
    root = temp_repo(
        parent,
        "scope",
        {
            "iterano/app.py": context + "value = 1\n",
            "iterano/pair.py": "def trip_status(trip):\n    return trip.status\n",
            "iterano/pair2.py": "def trip_status(trip):\n    return trip.state\n",
            "iterano/lonely.py": "def trip_verdict(trip):\n    return trip.state\n",
            "iterano/sets.py": 'STATUSES = frozenset({"new", "done", "failed"})\n'
            'OTHER = set({"new", "done", "cancelled"})\n',
            "iterano/gone.py": 'version.status = "ready"\n',
        },
    )
    (root / "iterano/app.py").write_text(context + 'version.status = "ready"\n', encoding="utf-8")
    write_files(root, {"iterano/new.py": 'value = 1\nversion.status = "ready"\n'})
    git(root, "rm", "-q", "iterano/gone.py")
    return root


def diff_checks(root: Path) -> list[str]:
    bad = []
    changed = candidates_from(root, scan(root, diff_scope(root, default_base(root), [])))
    keys = {(item.path, item.line, item.card) for item in changed}
    if ("iterano/app.py", 61, "C4") not in keys:
        bad.append("дифф: не найдена изменённая строка C4")
    if ("iterano/new.py", 2, "C4") not in keys:
        bad.append("дифф: не найден новый файл")
    if any(card == "C4" and path == "iterano/app.py" and line < 61 for path, line, card in keys):
        bad.append("дифф: неизменённая строка попала в кандидаты")
    if any(path == "iterano/gone.py" for path, _, _ in keys):
        bad.append("дифф: удалённый файл попал в кандидаты")
    return bad


def area_and_pair_checks(root: Path) -> list[str]:
    bad = []
    area = candidates_from(root, scan(root, area_scope(root, ["iterano/app.py"])))
    app_lines = {item.line for item in area if item.card == "C4"}
    if app_lines != {61}:
        bad.append(f"область: ожидалась только строка 61 с C4, получено {sorted(app_lines)}")

    body = file_fragment(root, "iterano/app.py", 30).splitlines()
    if "   15 | row 15" not in body or "   55 | row 55" not in body:
        bad.append("контекст: окно 15 до и 25 после не собрано")
    if len(body) != 2 + 41:
        bad.append(f"контекст: ожидалось 41 строку тела, получено {len(body) - 2}")

    everything = candidates_from(root, scan(root, area_scope(root, ["iterano/"])))
    paired = [item for item in everything if item.card == "C5"]
    if not any(item.fragment.count("# Fragment") == 2 for item in paired):
        bad.append("C5: пара функций не дала оба фрагмента")
    if not any(item.manual for item in paired):
        bad.append("C5: одинокая функция не отдана на ручную проверку")
    if not any(item.fragment.count("# Fragment") == 2 for item in everything if item.card == "C9"):
        bad.append("C9: два совпадающих набора не дали оба фрагмента")
    return bad


def scope_checks(parent: Path) -> list[str]:
    root = scope_repo(parent)
    return diff_checks(root) + area_and_pair_checks(root)


def eval_repo(parent: Path) -> tuple[Path, Path, Path]:
    root = temp_repo(parent, "eval", {"iterano/cases.py": CASES, "iterano/clean.py": "value = 1\n"})
    mock = parent / "mock_jev.py"
    mock.write_text(MOCK, encoding="utf-8")
    mock.chmod(0o755)
    call_log = parent / "mock-calls.log"
    return root, mock, call_log


def first_pass(root: Path, command: str, call_log: Path) -> list[str]:
    bad = []
    code, out = run_tool(
        root, "--area", "iterano/cases.py", "--bb-command", command,
        env={"MOCK_CALLS": str(call_log)},
    )
    calls = len(call_log.read_text(encoding="utf-8").splitlines()) if call_log.exists() else 0
    if code != 0:
        bad.append(f"код возврата {code}: {out}")
    if "iterano/cases.py:3 | C4" in out:
        bad.append("clean с p_clean=0.85 не отсеян")
    if "iterano/cases.py:4 | C6 | clean | p_dirty=0.1 p_clean=0.8499 p_unclear=0.0501" not in out:
        bad.append("0.8499 не эскалирован без округления")
    for expected in (
        "cases.py:2 | C1 | dirty",
        "cases.py:8 | C7 | unclear",
        "cases.py:6 | C2 | ошибка: невалидный JSON",
        "cases.py:9 | C8 | ошибка: отказ CLI",
    ):
        if expected not in out:
            bad.append(f"нет эскалации: {expected}")
    if "кандидатов: 7 / отсеяно: 1 / осталось: 6" not in out:
        bad.append("счётчики первого прогона не сходятся")
    if calls != 7:
        bad.append(f"ожидалось 7 вызовов Jev, получено {calls}")
    return bad


def threshold_and_limit_checks(root: Path, command: str) -> list[str]:
    bad = []
    code, out = run_tool(
        root, "--area", "iterano/cases.py", "--clean-threshold", "0.5", "--bb-command", command
    )
    if "C6" in out or "кандидатов: 7 / отсеяно: 2 / осталось: 5" not in out:
        bad.append("порог 0.5 не отсеял clean 0.8499")

    code, out = run_tool(
        root, "--area", "iterano/cases.py", "--max-requests", "2", "--bb-command", command
    )
    if "лимит запросов" not in out or "кандидатов: 7 / отсеяно: 1 / осталось: 6" not in out:
        bad.append("лимит запросов не эскалировал остаток")
    return bad


def empty_checks(root: Path, command: str, parent: Path) -> list[str]:
    log = parent / "empty-calls.log"
    code, out = run_tool(
        root, "--area", "iterano/clean.py", "--bb-command", command, env={"MOCK_CALLS": str(log)}
    )
    bad = []
    if (
        "кандидатов нет — Jev не вызывался" not in out
        or "кандидатов: 0 / отсеяно: 0 / осталось: 0" not in out
    ):
        bad.append("пустой набор не дал нулевую сводку")
    if log.exists():
        bad.append("пустой набор вызвал Jev")
    return bad


def json_output_checks(root: Path, command: str) -> list[str]:
    bad: list[str] = []
    listing = execute(
        root, "--area", "iterano/cases.py", "--list-candidates", "--json", "--bb-command", command
    )
    try:
        document = json.loads(listing.stdout)
    except json.JSONDecodeError:
        return [f"JSON кандидатов не разобран: {listing.stdout + listing.stderr}"]
    if (listing.returncode or document["counts"]["candidates"] != 7
            or len(document["candidates"]) != 7):
        bad.append("JSON кандидатов не совпал с офлайн-обзором")
    report = execute(
        root, "--area", "iterano/cases.py", "--max-requests", "2", "--json",
        "--bb-command", command,
    )
    try:
        document = json.loads(report.stdout)
    except json.JSONDecodeError:
        return [*bad, f"JSON отчёта не разобран: {report.stdout + report.stderr}"]
    expected_counts = {
        "candidates": 7, "discarded": 1, "escalated": 6, "manual": 0, "measured": 2, "unmeasured": 5
    }
    if document["counts"] != expected_counts:
        bad.append(f"JSON: счётчики не сошлись: {document['counts']}")
    if not any(item["reason"] == "лимит запросов" for item in document["escalated"]):
        bad.append("JSON: остаток бюджета не ушёл в эскалации")
    return bad


def eval_checks(parent: Path) -> list[str]:
    root, mock, call_log = eval_repo(parent)
    command = str(mock)
    return (
        first_pass(root, command, call_log)
        + threshold_and_limit_checks(root, command)
        + empty_checks(root, command, parent)
        + json_output_checks(root, command)
    )


SLOW_FIXTURE = 'def decide(job):\n    return "failed" if job.status == "failed" else "generating"\n'


def slow_fixture(parent: Path, name: str, source: str) -> tuple[Path, Path]:
    root = temp_repo(parent, name, {"iterano/slow.py": SLOW_FIXTURE})
    mock = parent / f"mock_{name}.py"
    mock.write_text(source, encoding="utf-8")
    mock.chmod(0o755)
    return root, mock


def timeout_checks(parent: Path) -> list[str]:
    root, mock = slow_fixture(parent, "slow", MOCK)
    code, out = run_tool(
        root,
        "--area",
        "iterano/slow.py",
        "--bb-command",
        str(mock),
        "--timeout",
        "0.3",
        env={"MOCK_SLEEP": "1"},
    )
    if code != 0 or "таймаут" not in out:
        return [f"таймаут не эскалирован: {out}"]
    return []


def parse_checks() -> list[str]:
    bad = []
    valid = parse_answer(
        '{"verdict": "clean", "p_dirty": 0.01, "p_clean": 0.85, "p_unclear": 0.14}'
    )
    if valid.verdict != CLEAN or valid.probabilities["clean"] != 0.85:
        bad.append("валидный ответ разобран неверно")
    for broken in (
        "not json",
        '{"verdict": "maybe", "p_dirty": 0.1, "p_clean": 0.1, "p_unclear": 0.8}',
        '{"verdict": "clean", "p_dirty": 0.1, "p_clean": 1.5, "p_unclear": 0.8}',
        '{"verdict": "clean", "p_dirty": 0.1, "p_clean": null, "p_unclear": 0.8}',
    ):
        if parse_answer(broken).error is None:
            bad.append(f"плохой ответ принят: {broken}")
    if not is_discarded(Evaluation("clean", {"dirty": 0.15, "clean": 0.85, "unclear": 0}), 0.85):
        bad.append("clean ровно на пороге не отсеян")
    if is_discarded(Evaluation("clean", {"dirty": 0.15, "clean": 0.8499, "unclear": 0}), 0.85):
        bad.append("clean ниже порога отсеян")
    if is_discarded(Evaluation("dirty", {"dirty": 0.99, "clean": 0.85, "unclear": 0}), 0.85):
        bad.append("dirty отсеян")
    return bad


def declaration_checks(parent: Path) -> list[str]:
    root = temp_repo(
        parent,
        "declaration",
        {
            "iterano/router.py": "from fastapi import APIRouter\nrouter = APIRouter()\n",
        },
    )
    (root / "iterano/router.py").write_text(
        "from fastapi import APIRouter\n"
        "router = APIRouter()\n\n"
        '@router.get("/drafts")\n'
        "def list_drafts(db):\n"
        "    for draft in drafts:\n"
        "        draft.structure_json = poll(draft.run_id)\n"
        "    db.commit()\n",
        encoding="utf-8",
    )
    candidates = candidates_from(root, scan(root, diff_scope(root, default_base(root), [])))
    found = [item for item in candidates if item.card == "C14"]
    if not found or "db.commit()" not in found[0].fragment:
        return ["C14: GET с записью не собран во фрагмент"]
    return []


def fallback_checks(parent: Path) -> list[str]:
    """Старый bb CLI не переписывает --promptB64-stdin: значение уходит флагом."""
    root, mock = slow_fixture(parent, "fallback", MOCK_OLD)
    code, out = run_tool(root, "--area", "iterano/slow.py", "--bb-command", str(mock))
    if code != 0 or "iterano/slow.py:2 | C3 | dirty" not in out or "отказ CLI" in out:
        return [f"запасной путь --promptB64 не сработал: {out}"]
    return []


def selftest() -> int:
    bad: list[str] = []
    with tempfile.TemporaryDirectory() as path:
        parent = Path(path)
        for check in (
            scope_checks,
            eval_checks,
            timeout_checks,
            fallback_checks,
            declaration_checks,
        ):
            bad += check(parent)
        bad += parse_checks()
    return report(
        bad,
        "контекст и области, пары C5/C9, порог 0.85 и 0.8499, dirty, unclear, отказ, лимит, "
        "пустой набор, таймаут, запасной --promptB64 и C14 — офлайн, без ключа и сети",
    )


if __name__ == "__main__":
    sys.exit(main())
