#!/usr/bin/env python3
"""Итог полного набора тестов после мержа → задачи из `Closes` влитых PR (gf#283).

    python3 tools/post_merge.py prev      в stdout `run_id=` и `sha=` прошлого прогона
    python3 tools/post_merge.py verdict --junit F --prev-failed F --out-failed F \
        --base SHA --head SHA

Диапазон — коммиты от прошлого прогона, оставившего список упавших тестов (артефакт
`failed-tests`), до этого. Стойкий красный (тест не подтвердил успех на повторе либо упал
на повторе) ставит метку `post-merge-red` до обхода задач и переоткрывает задачи диапазона;
старый красный только комментируется. Нет обоих отчётов тестов — задачи не трогаются, код 2.
Нет списка прошлого прогона — переоткрываем закрытые задачи без ссылки на прошлую базу.
Закрытую как «не будем делать» не переоткрывать. Список упавших для следующего прогона пишется
только после подтверждения блока и обработки всех задач (иначе код 3). Снятие глобальной
метки `post-merge-red` выполняется только при зелёном прогоне на ветке `main` (при хотфиксе
метку снимает зелёный `post-merge` на `main` либо вручную мейнтейнер).
Окружение: GITHUB_REPOSITORY, GITHUB_TOKEN, GITHUB_RUN_ID, RUN_URL, GITHUB_REF.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import urllib.error
import urllib.request
from enum import StrEnum
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backlog import not_planned  # noqa: E402 — tools/ добавлен в путь строкой выше
from pr_link import closes  # noqa: E402

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
BASE_BRANCH = "main"
WORKFLOW = "post-merge.yml"
ARTIFACT = "failed-tests"
BLOCK_LABEL = "post-merge-red"
BLOCK_COLOR = "d93f0b"
BLOCK_DESC = "main красный после мержа: auto-merge заблокирован"
MAX_LISTED = 30
API_FAILED = 3  # код выхода: ошибка API на задаче; список упавших не записан


class Outcome(StrEnum):
    """Что сказать в комментарии задачи; переоткрывает только REOPENED."""

    REOPENED = "переоткрыта"
    STILL_OPEN = "уже открыта"
    NOT_PLANNED = "закрыта как «не будем делать», не переоткрыта"
    OLD_RED = "не переоткрыта"
    GREEN = "зелёный"


def repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def api(method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(  # noqa: S310 — адрес — API GitHub из окружения прогона
        f"{API}{path}", method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
        raw = r.read()
    return json.loads(raw) if raw else None


def prev() -> int:
    """Прошлый завершённый прогон на main, у которого остался список упавших."""
    me = int(os.environ["GITHUB_RUN_ID"])
    runs = api("GET", f"/repos/{repo()}/actions/workflows/{WORKFLOW}/runs"
                      "?branch=main&status=completed&per_page=30")["workflow_runs"]
    for run in runs:
        if run["id"] == me:
            continue
        arts = api("GET", f"/repos/{repo()}/actions/runs/{run['id']}/artifacts")["artifacts"]
        if any(a["name"] == ARTIFACT and not a["expired"] for a in arts):
            print(f"run_id={run['id']}\nsha={run['head_sha']}")
            return 0
    print("run_id=\nsha=")
    return 0


def _parse_junit_outcomes(path: Path) -> tuple[set[str], set[str]] | None:
    """`(упавшие, явно прошедшие)` из отчёта JUnit; отчёта нет — None."""
    if not path.is_file():
        return None
    failed: set[str] = set()
    passed: set[str] = set()
    # отчёт пишет наш же pytest в этом прогоне — не чужие данные
    for case in ElementTree.parse(path).iter("testcase"):  # noqa: S314
        name = f"{case.get('classname', '')}::{case.get('name')}"
        if case.find("failure") is not None or case.find("error") is not None:
            failed.add(name)
        elif case.find("skipped") is None:
            passed.add(name)
    return failed, passed


def failed_tests(path: Path) -> set[str] | None:
    """Упавшие тесты отчёта JUnit; отчёта нет — None."""
    parsed = _parse_junit_outcomes(path)
    return None if parsed is None else parsed[0]


def merge_junit_failures(
    first_xml: Path, retry_xml: Path | None = None,
) -> tuple[set[str], set[str]] | None:
    """Свести два JUnit-отчёта в `(стойкие, флапающие)`; нет обоих отчётов — None."""
    first = _parse_junit_outcomes(first_xml)
    retry = _parse_junit_outcomes(retry_xml) if retry_xml is not None else None
    if first is None:
        return None if retry is None else (set(retry[0]), set())
    if retry is None:
        return set(first[0]), set()
    first_failed, _first_passed = first
    retry_failed, retry_passed = retry
    flaky = first_failed & retry_passed
    persistent = (first_failed - retry_passed) | retry_failed
    return persistent, flaky


def set_automerge_block(active: bool) -> None:
    """Включить или снять метку стоп-крана `post-merge-red` на репозитории."""
    label_path = f"/repos/{repo()}/labels/{BLOCK_LABEL}"
    if active:
        try:
            api("POST", f"/repos/{repo()}/labels", {
                "name": BLOCK_LABEL, "color": BLOCK_COLOR, "description": BLOCK_DESC,
            })
        except urllib.error.HTTPError as err:
            if err.code != 422:
                raise
            api("GET", label_path)
        return
    try:
        api("DELETE", label_path)
    except urllib.error.HTTPError as err:
        if err.code != 404:
            raise


def _is_main_ref() -> bool:
    ref = os.environ.get("GITHUB_REF", "refs/heads/main")
    ref_name = os.environ.get("GITHUB_REF_NAME", "")
    return ref == "refs/heads/main" and ref_name in {"", BASE_BRANCH}


def check_block() -> int:
    """Проверить стоп-кран `post-merge-red`: 1 — активен, 0 — снят."""
    try:
        api("GET", f"/repos/{repo()}/labels/{BLOCK_LABEL}")
    except urllib.error.HTTPError as err:
        if err.code == 404:
            print(f"стоп-кран {BLOCK_LABEL} снят")
            return 0
        raise
    print(f"::error::стоп-кран {BLOCK_LABEL} активен: auto-merge заблокирован")
    return 1


def merged_tasks(base: str, head: str) -> dict[str, set[int]]:
    """Задачи из `Closes` PR, влитых между base и head: `owner/repo#N` → номера PR."""
    if base:
        shas = [c["sha"] for c in api("GET", f"/repos/{repo()}/compare/{base}...{head}")["commits"]]
    else:
        shas = [head]
    tasks: dict[str, set[int]] = {}
    for sha in shas:
        for pr in api("GET", f"/repos/{repo()}/commits/{sha}/pulls"):
            if pr.get("merged_at") and pr["base"]["ref"] == BASE_BRANCH:
                for ref in closes(pr.get("body") or "", repo()):
                    tasks.setdefault(ref, set()).add(pr["number"])
    return tasks


def listed(tests: list[str]) -> str:
    lines = "\n".join(f"- `{t}`" for t in tests[:MAX_LISTED])
    more = f"\n- … и ещё {len(tests) - MAX_LISTED}" if len(tests) > MAX_LISTED else ""
    return f"{lines}{more}"


def comment(outcome: Outcome, new_red: list[str], prs: str, run_url: str) -> str:
    """Текст комментария в задачу; new_red — тесты, упавшие в этом прогоне."""
    if outcome is Outcome.REOPENED:
        return (f"Переоткрыта: после мержа {prs} полный набор упал. "
                f"Прогон: {run_url}\n\n{listed(new_red)}")
    if outcome is Outcome.STILL_OPEN:
        return (f"После мержа {prs} полный набор упал; задача и так открыта. "
                f"Прогон: {run_url}\n\n{listed(new_red)}")
    if outcome is Outcome.NOT_PLANNED:
        return (f"После мержа {prs} полный набор упал, но задача закрыта как «не будем делать» — "
                f"не переоткрыта. Прогон: {run_url}\n\n{listed(new_red)}")
    if outcome is Outcome.OLD_RED:
        return (f"Полный набор после мержа {prs}: `main` красный, но эти тесты падали и до него — "
                f"задача не переоткрыта. Прогон: {run_url}")
    return f"Полный набор после мержа {prs} зелёный. Прогон: {run_url}"


def reopen(num: str) -> Outcome:
    """Открыть задачу, если она закрыта; закрытую как «не будем делать» — нет: это решение
    человека, красный набор его не отменяет. Состояние читается до записи."""
    issue = api("GET", f"/repos/{repo()}/issues/{num}")
    if issue["state"] == "open":
        return Outcome.STILL_OPEN
    if not_planned(issue.get("state_reason")):
        return Outcome.NOT_PLANNED
    api("PATCH", f"/repos/{repo()}/issues/{num}", {"state": "open"})
    return Outcome.REOPENED


def read_baseline(path: Path) -> set[str] | None:
    """Упавшие тесты прошлого прогона; файла нет — None: база неизвестна."""
    return set(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else None


def outcome_of(now: set[str], before: set[str] | None) -> Outcome:
    """Исход до того, как известно состояние задачи: переоткрытие уточнит его."""
    if not now:
        return Outcome.GREEN
    if before is None or now - before:
        return Outcome.REOPENED
    return Outcome.OLD_RED


def settle(ref: str, prs: set[int], now: set[str], before: set[str] | None) -> Outcome:
    """Одна задача: переоткрыть при новом красном и оставить комментарий."""
    num = ref.split("#")[1]
    outcome = outcome_of(now, before)
    if outcome is Outcome.REOPENED:
        outcome = reopen(num)
    new_red = sorted(now - (before or set()))
    text = comment(outcome, new_red, ", ".join(f"#{n}" for n in sorted(prs)), os.environ["RUN_URL"])
    api("POST", f"/repos/{repo()}/issues/{num}/comments", {"body": text})
    return outcome


def settle_all(tasks: dict[str, set[int]], now: set[str], before: set[str] | None) -> list[str]:
    """Все задачи диапазона; ошибка API на одной не останавливает остальные. Возвращает
    задачи, на которых она случилась."""
    failed = []
    for ref, prs in sorted(tasks.items()):
        if ref.split("#")[0] != repo():
            print(f"::warning::{ref}: задача другого репозитория, токен прогона её не переоткроет")
            continue
        try:
            print(f"{ref}: {settle(ref, prs, now, before).value}")
        except OSError as error:  # URLError и HTTPError — его потомки
            print(f"::error::{ref}: ошибка API, задача не обработана: {error}")
            failed.append(ref)
    return failed


def _check_main_head(head: str) -> bool | None:
    """True — актуальный main, False — устаревший SHA, None — некорректный ответ API."""
    current = api("GET", f"/repos/{repo()}/commits/{BASE_BRANCH}")
    cur_sha = current.get("sha") if isinstance(current, dict) else None
    if not isinstance(cur_sha, str) or not cur_sha.strip():
        print("::error::некорректный ответ GET /commits/main — отсутствует sha")
        return None
    if head and cur_sha != head:
        print(f"::warning::прогон {head} устарел (main={cur_sha}) — состояние не изменяется")
        return False
    return True


def _run_main_verdict(a: argparse.Namespace, now: set[str]) -> int:
    try:
        status = _check_main_head(a.head)
        if status is None:
            return API_FAILED
        if not status:
            return 1 if now else 0
        if now:
            set_automerge_block(True)
        tasks = merged_tasks(a.base, a.head)
        failed = settle_all(tasks, now, read_baseline(Path(a.prev_failed)))
        if failed:
            print(f"::error::не обработаны: {', '.join(failed)}; метка и база не изменены")
            return API_FAILED
        if not now:
            set_automerge_block(False)
    except OSError as error:
        print(f"::error::ошибка API при проверке main или обновлении задач: {error}")
        return API_FAILED
    Path(a.out_failed).write_text("".join(f"{t}\n" for t in sorted(now)), encoding="utf-8")
    return 1 if now else 0


def verdict(a: argparse.Namespace) -> int:
    retry_arg = getattr(a, "retry_junit", None)
    retry_path = Path(retry_arg) if retry_arg else None
    merged = merge_junit_failures(Path(a.junit), retry_path)
    if merged is None:
        print("::error::отчёта тестов нет — набор не дошёл до конца; задачи не трогаю")
        return 2
    now, _flaky = merged
    if not _is_main_ref():
        print("::warning::прогон не на main — метка и задачи не изменяются")
        return 1 if now else 0
    return _run_main_verdict(a, now)


# ---------------------------------------------------------------------------
# selftest: без сети — api и список задач подменены
# ---------------------------------------------------------------------------

RUN_ENV = {
    "GITHUB_REPOSITORY": "o/r",
    "RUN_URL": "u",
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_REF_NAME": "main",
}


class FakeApi:
    """Локальная заглушка GitHub API: помнит вызовы, тексты и сбойные номера задач."""

    def __init__(
        self, issues: dict[str, dict], failing: set[str] | frozenset[str] = frozenset(),
    ) -> None:
        self.bodies: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []
        self.issues = issues
        self.broken = frozenset(failing)

    def __call__(self, method: str, path: str, body: dict | None = None):
        self.calls.append((method, path))
        if method == "GET" and "/commits/" in path:
            return {"sha": "b"}
        if "/labels" in path:
            return {"name": BLOCK_LABEL}
        if method == "POST" and body is not None:
            self.bodies[path.split("/")[5]] = body["body"]
        num = path.split("/")[5]
        if num in self.broken:
            raise urllib.error.URLError("сеть")
        return self.issues[num] if method == "GET" else None

    def wrote(self, method: str, num: str) -> bool:
        return any(m == method and p.startswith(f"/repos/o/r/issues/{num}") for m, p in self.calls)


def run_verdict(api_stub: FakeApi, baseline: str | None, dest: Path) -> tuple[int, bool]:
    """verdict с тестом t::bad в красном; результат — код выхода и записан ли список упавших."""
    from unittest import mock
    junit, prev, out = dest / "j.xml", dest / "prev.txt", dest / "out.txt"
    junit.write_text('<testsuite><testcase classname="t" name="bad"><failure/></testcase>'
                     "</testsuite>", encoding="utf-8")
    if baseline is not None:
        prev.write_text(baseline, encoding="utf-8")
    ns = argparse.Namespace(junit=str(junit), prev_failed=str(prev), out_failed=str(out),
                            base="a", head="b")
    tasks = {f"o/r#{n}": {int(n) + 10} for n in api_stub.issues}
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch(f"{__name__}.api", api_stub), \
            mock.patch(f"{__name__}.merged_tasks", lambda *_: tasks), \
            contextlib.redirect_stdout(io.StringIO()):  # вывод прогона самопроверке не нужен
        return verdict(ns), out.exists()


def closed(reason: str) -> dict:
    return {"state": "closed", "state_reason": reason}


def selftest_verdict() -> list[str]:
    """Переоткрытие: закрытая — открывается; «не будем делать» и неизвестная база — нет; ошибка
    API на первой задаче не отнимает вторую и не пишет базу для следующего прогона."""
    import tempfile
    both = {"1": closed("completed"), "2": closed("completed")}
    cases = {  # название → (задачи, сломанные, база) и ждём (код, список записан, PATCH 1, PATCH 2)
        "новый красный": ((both, frozenset(), ""), (1, True, True, True)),
        "не будем делать": (({**both, "1": closed("not_planned")}, frozenset(), ""),
                            (1, True, False, True)),
        "базы нет": ((both, frozenset(), None), (1, True, True, True)),
        "ошибка API на первой": ((both, frozenset({"1"}), ""), (API_FAILED, False, False, True)),
        "уже открыта": (({**both, "1": {"state": "open"}}, frozenset(), ""),
                        (1, True, False, True)),
    }
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, ((issues, broken, base), want) in cases.items():
            stub, dest = FakeApi(issues, broken), Path(tmp) / name.replace(" ", "-")
            dest.mkdir()
            code, written = run_verdict(stub, base, dest)
            got = (code, written, stub.wrote("PATCH", "1"), stub.wrote("PATCH", "2"))
            if got != want:
                bad.append(f"{name}: код, список, PATCH 1, PATCH 2 = {got}, ждали {want}")
            if name == Outcome.STILL_OPEN and stub.bodies["1"].startswith("Переоткрыта"):
                bad.append("уже открытая — в комментарии «Переоткрыта», хотя её не открывали")
    return bad


def _http_err_stub(code: int):
    from email.message import Message

    def stub(_method: str, path: str, _body: dict | None = None):
        raise urllib.error.HTTPError(path, code, "err", Message(), None)

    return stub


def _raised_http(action) -> bool:
    hit = False
    try:
        action()
    except urllib.error.HTTPError:
        hit = True
    return hit


def _selftest_block_api() -> list[str]:
    from unittest import mock

    def post_422_get_ok(method: str, path: str, _body: dict | None = None):
        if method == "POST":
            return _http_err_stub(422)(method, path)
        return {"name": BLOCK_LABEL}

    with mock.patch.dict(os.environ, RUN_ENV):
        with mock.patch(f"{__name__}.api", post_422_get_ok):
            set_automerge_block(True)
        with mock.patch(f"{__name__}.api", _http_err_stub(404)):
            set_automerge_block(False)
        checks = []
        for action in (lambda: set_automerge_block(True), lambda: set_automerge_block(False),
                       check_block):
            with mock.patch(f"{__name__}.api", _http_err_stub(500)):
                checks.append(_raised_http(action))
    ok = all(checks) and outcome_of({"t::a"}, {"t::a"}) is Outcome.OLD_RED
    return [] if ok else ["стоп-кран (HTTP 500) или OLD_RED не проверены"]


def selftest() -> int:
    """Текст комментария по исходам, чтение отчёта JUnit и переоткрытие — без сети."""
    import tempfile
    bad = []
    if not comment(Outcome.REOPENED, ["a::b"], "#1", "u").startswith("Переоткрыта"):
        bad.append("новый красный — не «Переоткрыта»")
    if "падали и до него" not in comment(Outcome.OLD_RED, [], "#1", "u"):
        bad.append("старый красный — не «падали и до него»")
    if "не будем делать" not in comment(Outcome.NOT_PLANNED, ["a::b"], "#1", "u"):
        bad.append("закрыта как «не будем делать» — не сказано")
    if comment(Outcome.STILL_OPEN, ["a::b"], "#1", "u").startswith("Переоткрыта"):
        bad.append("уже открытая — названа «Переоткрыта», хотя её не открывали")
    if Outcome.GREEN not in comment(Outcome.GREEN, [], "#1", "u"):
        bad.append("зелёный — не «зелёный»")
    with tempfile.TemporaryDirectory() as d:
        junit = Path(d) / "j.xml"
        junit.write_text('<testsuite><testcase classname="t" name="ok"/><testcase classname="t" '
                         'name="bad"><failure/></testcase></testsuite>', encoding="utf-8")
        if failed_tests(junit) != {"t::bad"} or failed_tests(Path(d) / "нет.xml") is not None:
            bad.append("отчёт JUnit: упавшие или отсутствие отчёта")
    bad += selftest_verdict() + _selftest_block_api()
    for line in bad:
        print("✗ " + line)
    if not bad:
        print("самопроверка пройдена: комментарий по исходам, отчёт JUnit, переоткрытие: "
              "«не будем делать», нет базы, ошибка API")
    return 1 if bad else 0


if __name__ == "__main__":  # pragma: no cover
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prev")
    sub.add_parser("check-block")
    v = sub.add_parser("verdict")
    v.add_argument("--junit", required=True)
    v.add_argument("--retry-junit", default="")
    v.add_argument("--prev-failed", required=True)
    v.add_argument("--out-failed", required=True)
    v.add_argument("--base", default="")
    v.add_argument("--head", required=True)
    args = p.parse_args()
    if args.cmd == "prev":
        sys.exit(prev())
    if args.cmd == "check-block":
        sys.exit(check_block())
    sys.exit(verdict(args))
