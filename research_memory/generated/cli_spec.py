"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

from typing import TypedDict


class _CliArgRequired(TypedDict):
    help: str
    name: str


class CliArgDict(_CliArgRequired, total=False):
    action: str
    choices: list[str]
    default: int | str | list[str]
    required: bool
    type: str


class CliCommandDict(TypedDict):
    args: list[CliArgDict]
    help: str
    name: str


CLI_COMMANDS: list[CliCommandDict] = [{'args': [],
  'help': 'Инвентаризировать источники и пересобрать локальный индекс.',
  'name': 'build'},
 {'args': [{'action': 'store_true', 'help': 'Вывод в JSON.', 'name': '--json'},
           {'action': 'append', 'default': [], 'help': 'Путь к архиву.', 'name': '--archive'}],
  'help': 'Вывести воспроизводимый перечень источников и пропусков.',
  'name': 'inventory'},
 {'args': [{'help': 'Текст вопроса.', 'name': 'query'},
           {'default': 5, 'help': 'Число результатов.', 'name': '--limit', 'type': 'int'},
           {'choices': ['hybrid', 'lexical', 'history'],
            'default': 'hybrid',
            'help': 'Режим поиска.',
            'name': '--mode'},
           {'action': 'store_true', 'help': 'Вывод в JSON.', 'name': '--json'}],
  'help': 'Поиск по словам, понятиям и связям с условиями и ограничениями.',
  'name': 'search'},
 {'args': [{'help': 'Постановка задачи или вопрос.', 'name': 'query'},
           {'default': 5, 'help': 'Число источников.', 'name': '--limit', 'type': 'int'}],
  'help': 'Краткая общая сводка для агента, resume и Рундо.',
  'name': 'context'},
 {'args': [{'action': 'store_true', 'help': 'Вывод в JSON.', 'name': '--json'}],
  'help': 'Карта пробелов по темам, видам доказательств и приоритетам.',
  'name': 'gaps'},
 {'args': [{'help': 'Исследовательский вопрос.', 'name': '--question', 'required': True},
           {'help': 'Название метода.', 'name': '--method', 'required': True},
           {'default': 'unspecified',
            'help': 'Выборка и разбиение.',
            'name': '--dataset-split'},
           {'default': 0, 'help': 'Seed эксперимента.', 'name': '--seed', 'type': 'int'},
           {'default': '',
            'help': 'Исполнитель (автоматически если пусто).',
            'name': '--executor'},
           {'default': '', 'help': 'Отличие от похожего опыта.', 'name': '--diff'},
           {'default': '', 'help': 'ID воспроизводимого запуска.', 'name': '--reproduces'},
           {'default': '', 'help': 'Причина воспроизведения.', 'name': '--reason'},
           {'default': '',
            'help': 'ID прерванного или упавшего запуска.',
            'name': '--retry-of'},
           {'default': '',
            'help': 'ID предварительной проверки (precheck).',
            'name': '--check-id'}],
  'help': 'Управляемый запуск команды с автоматической регистрацией протокола и исхода.',
  'name': 'run'},
 {'args': [{'help': 'Исследовательский вопрос или тема обзора.', 'name': 'query'},
           {'default': '',
            'help': 'JSON протокола опыта (необязательно).',
            'name': '--protocol-json'},
           {'default': '', 'help': 'Исполнитель.', 'name': '--executor'},
           {'default': 5, 'help': 'Число источников.', 'name': '--limit', 'type': 'int'}],
  'help': 'Предварительная проверка истории до опыта или обзора с сохранением решения.',
  'name': 'precheck'},
 {'args': [{'help': 'Краткое название вывода.', 'name': '--title', 'required': True},
           {'help': 'Содержание обзора.', 'name': '--body', 'required': True},
           {'help': 'Относительный путь источника.', 'name': '--source-path', 'required': True},
           {'default': 'line:1', 'help': 'Место в источнике.', 'name': '--locator'},
           {'help': 'Цитата для проверки.', 'name': '--quote', 'required': True},
           {'default': 'unspecified',
            'help': 'Область применимости.',
            'name': '--applicability'},
           {'default': 'обновление источника',
            'help': 'Условие пересмотра.',
            'name': '--revision-trigger'},
           {'default': '', 'help': 'Пределы проверки.', 'name': '--limitations'},
           {'default': '', 'help': 'Тема карты.', 'name': '--topic'},
           {'default': 'literature', 'help': 'Вид выборки.', 'name': '--evidence-scope'},
           {'help': 'ID предварительной проверки.', 'name': '--check-id', 'required': True}],
  'help': 'Сохранить результат обзора литературы без кода и номера задачи как кандидата.',
  'name': 'record-review'},
 {'args': [{'help': 'ID записи знания.', 'name': '--record-id', 'required': True},
           {'help': 'Относительный путь источника.', 'name': '--source-path', 'required': True},
           {'help': 'Проверяемая цитата.', 'name': '--quote', 'required': True},
           {'default': 'exact', 'help': 'Точное место в источнике.', 'name': '--locator'}],
  'help': 'Проверить точную цитату по источнику без модели.',
  'name': 'verify-citation'},
 {'args': [{'action': 'append', 'default': [], 'help': 'Изменённый путь.', 'name': '--path'}],
  'help': 'CI-проверка битых ссылок и незарегистрированных результатов в диффе.',
  'name': 'check-diff'},
 {'args': [{'action': 'store_true', 'help': 'Проверить без перезаписи.', 'name': '--check'}],
  'help': 'Сгенерировать производные модули из contract.json или проверить расхождения.',
  'name': 'codegen'},
 {'args': [], 'help': 'Запустить MCP stdio JSON-RPC сервер для агентов.', 'name': 'mcp'}]

GUARDED_RESEARCH_COMMANDS: tuple[str, ...] = ('genfacade:train',
 'genfacade:eval',
 'genfacade:realtest',
 'genfacade:baseline',
 'genfacade:calibrate',
 'genfacade:rest-em',
 'tools/train_editor.py',
 'tools/retrain.sh',
 'tools/final_eval',
 'tools/final_eval.py',
 'tools/facadebench_defects.py')
