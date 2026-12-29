"""Промпты ролей: границы записи, формат артефакта и запрет публикации.

Промпт — часть протокола прогона; контроллер проверяет результат файлом, а не словами модели.
"""

from __future__ import annotations

from dataclasses import dataclass

from tools.bb.rundo.config import Role

ACCEPTANCE_SCOPE = (
    "В требования и шаги Jev входят результат задачи и проверки, выполнимые до приёмки. "
    "Артефакты и действия самого Рундо проверяет контроллер. В частности, локальный "
    "черновик pr.json, его форму и ссылку на задачу контроллер проверяет после приёмки. "
    "Такие условия поставки не включай в R-ID и шаги Jev."
)

PLAN_SCHEMA = """{
  "requirements": [{"id": "R1", "text": "..."}],
  "steps": [{"text": "...", "requirementIds": ["R1"]}],
  "spec": {"refs": ["openspec/specs/..."], "gap": false},
  "paths": [{"path": "genfacade/...", "purpose": "implementation"}],
  "contract": "known | new | unknown",
  "evidenceTests": ["tests/test_....py::test_existing_compatibility"],
  "red": {"nodeId": "tests/test_....py::test_name", "marker": "буквальный текст падения"}
}"""


@dataclass(frozen=True)
class PromptContext:
    number: str
    worktree: str
    exchange: str
    request: str


def _preamble(role: Role, context: PromptContext) -> str:
    return (
        f"Ты — роль «{role.value}» пайплайна gf#{context.number}. "
        f"Работай в дереве {context.worktree}; перед тестами активируй его .venv.\n"
        f"Каталог обмена прогона: {context.exchange}.\n"
        "Запрещено: GitHub, коммиты, push, выкладка, чтение секретов, правки вне своей роли.\n\n"
    )


def _research_context_block(context: PromptContext) -> str:
    from pathlib import Path

    from research_memory.adapter import format_agent_context

    block = format_agent_context(
        repo_root=Path(context.worktree), query=context.request, limit=5
    )
    return f"\n{block}\n" if block else ""


def plan_prompt(context: PromptContext) -> str:
    rm_block = _research_context_block(context)
    return _preamble(Role.PLAN, context) + rm_block + (
        "Прочитай постановку и применимую спеку, затем запиши plan.json ровно такой формы:\n"
        f"{PLAN_SCHEMA}\n\n"
        "Требования — из постановки, каждый шаг ссылается на их R-ID и покрывает все.\n"
        f"{ACCEPTANCE_SCOPE}\n"
        "evidenceTests — точные node ID до восьми тестов, в том числе существующих, чьи\n"
        "утверждения нужны Jev помимо red.nodeId. Объяви файлы этих тестов в paths как test.\n"
        "В шагах назови, какие проверки доказывают каждый R-ID. Пустой список допустим,\n"
        "если красный и зелёный прогоны покрывают все критерии.\n"
        "paths — точные относительные пути с назначением spec, task, test или implementation.\n"
        "red.nodeId — точный pytest node ID существующего или будущего теста, который\n"
        "напишет следующий DeepSeek на этапе красной проверки; red.marker — непустая\n"
        "буквальная строка, которую тестировщик заложит в ожидаемое падение. Оба поля\n"
        "обязательны. Для инфраструктуры допустим пустой spec.refs. Если решение и спека требуют\n"
        "правки — приведи спеку в соответствие по docs/shared/SDD.md и укажи её в paths.\n"
        "Не пиши тест и реализацию. Постановка:\n"
        f"{context.request}\n"
    )


def gemini_prompt(context: PromptContext) -> str:
    return _preamble(Role.GEMINI, context) + (
        "Проверь plan.json по правилам проекта: требования из постановки, исполнимость шагов,\n"
        "достаточность проверок, честность spec.gap и границы путей. Прочитай gate.json:\n"
        "в нём причина, по которой тебя позвали, и SHA-256 плана.\n"
        "Запиши gemini.json: {\"planSha256\": <из gate.json>, \"verdict\": \"approved\" |\n"
        "\"changes_requested\" | \"rejected\", \"findings\": [{\"severity\", \"area\",\n"
        "\"summary\", \"detail\"}]}. Одобряй только тот план, который действительно видел.\n"
        "Файлы дерева не меняй — только gemini.json.\n"
    )


def red_prompt(context: PromptContext) -> str:
    return _preamble(Role.RED, context) + (
        "Прочитай plan.json и напиши только объявленный тест для red.nodeId.\n"
        "Тест должен падать до реализации с буквальной строкой red.marker в сообщении.\n"
        "Не создавай и не правь реализацию, спеку или задачу; не подгоняй тест под код.\n"
    )


def implementation_prompt(context: PromptContext) -> str:
    return _preamble(Role.IMPLEMENTATION, context) + (
        "Прочитай plan.json и gemini.json, если он существует. Реализуй шаги плана\n"
        "в объявленных путях с учётом ревью.\n"
        "Файл теста не меняй ни на байт: контроллер сверяет его хеш.\n"
        "Можешь запустить целевой тест. Быстрый прогон check.sh запустит контроллер.\n"
        "Ничего не коммить; правки — только в worktree.\n"
    )


def draft_prompt(context: PromptContext) -> str:
    return _preamble(Role.DRAFT, context) + (
        "Прочитай plan.json, приёмку и логи проверок. Запиши pr.json:\n"
        "{\"title\": \"<Conventional Commits>\", \"body\": \"<Markdown>\"}.\n"
        f"В теле отдельной строкой — `Part of #{context.number}` или "
        f"`Closes #{context.number}` по\n"
        "docs/agents/tasks.md; другие слова закрытия запрещены. Ничего не публикуй:\n"
        "черновик остаётся локальным файлом.\n"
    )


BUILDERS = {
    Role.PLAN: plan_prompt,
    Role.GEMINI: gemini_prompt,
    Role.RED: red_prompt,
    Role.IMPLEMENTATION: implementation_prompt,
    Role.DRAFT: draft_prompt,
}


def build(role: Role, context: PromptContext) -> str:
    return BUILDERS[role](context)
