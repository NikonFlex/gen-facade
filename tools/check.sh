#!/bin/sh
# Все проверки проекта одним списком. Запускают CI и хук перед `git commit`
# (templates/githooks/pre-commit) — список живёт в одном месте.
#   sh tools/check.sh                полный прогон: все тесты, и долгие
#   sh tools/check.sh --fast         CI на PR (`fast`, gf#283): все тесты без долгих (метка slow)
#   sh tools/check.sh --commit       хук перед коммитом: мгновенные ruff и синтаксис изменённых файлов
#   sh tools/check.sh --quick        из быстрых тестов только затронутые (pytest-testmon)
#   sh tools/check.sh --project-only ночной аудит: проверки проекта без pytest (pytest идёт отдельно)
# Код 0 — всё прошло, 1 — что-то упало; у упавших печатается хвост вывода.
cd "$(dirname "$0")/.." || exit 1
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
if [ -x .venv/bin/python3 ]; then
    PATH="$PWD/.venv/bin:$PATH"
    export PATH
fi
failed=0
quick=""
fast=""
commit=""
project_only=""
[ "${1:-}" = "--quick" ] && quick=1
[ "${1:-}" = "--fast" ] && fast=1
[ "${1:-}" = "--commit" ] && commit=1
[ "${1:-}" = "--project-only" ] && project_only=1
. tools/quick_scope.sh

# У шага — его секунды: датчик долгого хука (gf#443), чтобы видеть, какой шаг тянет.
run() {
    name=$1
    shift
    start=$(date +%s)
    if out=$("$@" 2>&1); then
        echo "ok    $name ($(( $(date +%s) - start )) с)"
    else
        echo "FAIL  $name ($(( $(date +%s) - start )) с)"
        printf '%s\n' "$out" | tail -n 30 | sed 's/^/      /'
        failed=1
    fi
}

# Коммит не ждёт тестов: только мгновенное — стиль и синтаксис изменённых файлов.
# Тесты и самопроверки остаются в --fast (CI на PR), --quick и полном наборе.
if [ -n "$commit" ]; then
    run "ruff" ruff check .
    run "syntax" sh -c 'files=$(git -c core.quotePath=false diff --cached --name-only --diff-filter=ACM | grep "\.py$" || true); [ -z "$files" ] || printf "%s\n" "$files" | xargs -r python3 -m py_compile'
    exit $failed
fi

# Код 5 у pytest — «тестов не найдено»: пока их нет (или testmon не нашёл затронутых), это
# не ошибка. `python3 -m pytest`, а не `pytest`: в worktree команда `pytest` берёт
# editable-пакет из другой папки. testmon следит за кодом на Python, а не за конфигами и
# данными, — их ловит полный прогон в CI. `--testmon-forceselect`: с `-m` testmon сам отключает
# отбор и гоняет все быстрые тесты — 7 минут на коммит вместо 16 с (замер 05.11, gf#293).
coverage_report() {
    mkdir -p tmp
    rm -f tmp/coverage-pr.xml
    : > tmp/coverage-pr.stamp
}

pytest_or_none() {
    unset PYTHONDONTWRITEBYTECODE
    rm -f tmp/pytest.ok
    if [ -n "$quick" ]; then
        docs_only && { touch tmp/pytest.ok; return 0; }    # одни .md — тестам нечего проверять (tools/quick_scope.sh)
        seed_testmon             # новое дерево — база testmon соседнего дерева, а не все тесты
        python3 -m pytest -q -n auto --dist loadfile --testmon-nocollect --testmon-forceselect -m "not slow"
    elif [ -n "$fast" ]; then
        coverage_report
        python3 -m pytest -q -n auto -m "not slow" --dist loadfile --cov=genfacade --cov=lume --cov-report=
    else
        coverage_report
        python3 -m pytest -q --cov=genfacade --cov=lume --cov-report=
    fi
    code=$?
    if [ "$code" -eq 0 ] || [ "$code" -eq 5 ]; then
        if [ -z "$quick" ]; then
            python3 -m coverage xml --rcfile=/dev/null --include='genfacade/*,lume/*' -o tmp/coverage-pr.xml
        fi
        touch tmp/pytest.ok
        return 0
    fi
    return 1
}

# Строгий валидатор формы спек (openspec/README.md). Версия закреплена: обновлять осознанно,
# прогнав образец docs/examples/project/. Корень OpenSpec ищется от папки запуска.
openspec_validate() {
    (cd "$1" && OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@1.14.1 \
        validate --specs --strict --no-interactive)
}

run "ruff" ruff check .
run "ty" python3 tools/ty_gate.py
run "import-linter" env "PYTHONPATH=$PWD" lint-imports --cache-dir tmp/import-linter --no-logo
run "deptry" deptry genfacade lume
run "materials.js" python3 tools/materials.py
if command -v vulture >/dev/null 2>&1; then
    run "vulture" vulture genfacade lume tools --min-confidence 100
fi
run "ontology" python3 tools/gen_ontology.py
run "OpenAPI" python3 tools/gen_openapi_ts.py
run "tsc" npx -y typescript@7.0.2 --project jsconfig.json --noEmit
run "viewer JS" find genfacade/viewer/static -name '*.js' -exec sh -c '
    for file do
        node --input-type=module --check < "$file" || { echo "$file"; exit 1; }
    done
' sh {} +
if [ -z "$project_only" ]; then
    # pytest — фоном, пока идут остальные проверки; его строка — в конце.
    tests_out=$(mktemp)
    ( run "pytest" pytest_or_none; echo "failed=$failed" ) >"$tests_out" 2>&1 &
    tests_pid=$!
fi

# Самопроверки приборов — одним процессом (tools/selftests.py) вместо ~25 стартов Python.
run "selftests.py: все --selftest" python3 tools/selftests.py --quiet
run "agent_rules.py" python3 tools/agent_rules.py
run "context_budget.py" python3 tools/context_budget.py
run "spec_check.py" python3 tools/spec_check.py
run "spec_check.py: docs/examples/project" python3 tools/spec_check.py docs/examples/project
run "source_check.py" python3 tools/source_check.py
run "source_check.py: docs/examples/project" python3 tools/source_check.py docs/examples/project
run "paths_check.py" python3 tools/paths_check.py
run "paths_check.py: docs/examples/project" python3 tools/paths_check.py docs/examples/project
run "task_links.py" python3 tools/task_links.py
run "task_links.py: docs/examples/project" python3 tools/task_links.py docs/examples/project
run "scenario.py --control" python3 tools/scenario.py --control
run "req_status.py" python3 tools/req_status.py
run "req_status.py: docs/examples/project" python3 tools/req_status.py docs/examples/project
run "openspec validate --strict" openspec_validate .
run "openspec validate --strict: docs/examples/project" openspec_validate docs/examples/project
run "context_check.py" python3 tools/context_check.py
# data/ и materials/ — гигабайты чужих файлов вне git, поэтому только наши папки
run "jscpd" npx -y jscpd@5.3.3 -c .jscpd.json genfacade lume tests tools .agents research_memory/*.py

if [ -z "$project_only" ]; then
    wait "$tests_pid"
    grep -v '^failed=' "$tests_out"
    grep -q '^failed=1' "$tests_out" && failed=1
    rm -f "$tests_out"
    if [ -z "$quick" ] && [ -f tmp/pytest.ok ]; then
        run "diff-cover" python3 tools/diff_cover_gate.py
    fi
fi
exit $failed
