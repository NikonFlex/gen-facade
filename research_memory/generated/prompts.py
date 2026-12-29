"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

from research_memory.generated.enums import RefusalCode

REFUSAL_MESSAGES: dict[RefusalCode, str] = {
    RefusalCode('archive_unavailable'): (
        'Указанный архив недоступен и учтён в списке пропусков.'
    ),
    RefusalCode('citation_not_found'): (
        'Указанная цитата отсутствует в проверяемой версии источника.'
    ),
    RefusalCode('citation_source_missing'): (
        'Файл источника для проверки цитаты не найден.'
    ),
    RefusalCode('contract_drift'): (
        'Сгенерированные файлы контракта расходятся с единым описанием.'
    ),
    RefusalCode('db_error'): (
        'Ошибка транзакционной базы данных памяти исследований.'
    ),
    RefusalCode('duplicate_active_run'): (
        'Попытка с таким же протоколом уже выполняется другим или тем же исполнителем.'
    ),
    RefusalCode('duplicate_completed_run'): (
        'Такой протокол уже завершён; возвращён сохранённый результат.'
    ),
    RefusalCode('external_unverified'): (
        'Внешнее подтверждение не привязано к проверяемой версии источника.'
    ),
    RefusalCode('index_missing'): (
        'Индекс памяти исследований ещё не собран; выполните сборку build.'
    ),
    RefusalCode('index_unreadable'): (
        'Индекс памяти исследований не читается; запуск заблокирован до восстановления.'
    ),
    RefusalCode('invalid_transition'): (
        'Недопустимый переход состояния попытки исследования.'
    ),
    RefusalCode('missing_result_fields'): (
        'Для завершения попытки отсутствуют обязательные поля результата.'
    ),
    RefusalCode('precheck_required'): (
        'Перед запуском нужна предварительная проверка (research_memory precheck).'
    ),
    RefusalCode('precheck_stale'): (
        'Основание проверки устарело (изменился протокол или индекс); выполните precheck заново.'
    ),
    RefusalCode('protocol_invalid'): (
        'Протокол попытки исследования не соответствует обязательному формату.'
    ),
    RefusalCode('record_not_found'): (
        'Запись знания с указанным идентификатором не найдена.'
    ),
    RefusalCode('reproduction_requires_reason'): (
        'Для повторного запуска завершённого протокола нужны ссылка на оригинал и причина.'
    ),
    RefusalCode('run_not_found'): (
        'Попытка исследования с указанным идентификатором не найдена.'
    ),
    RefusalCode('similar_requires_diff'): (
        'Найден похожий опыт; для запуска необходимо явно описать отличие.'
    ),
}

CONTEXT_HEADER = "## Контекст Research Memory (до планирования и запуска)"
CONTEXT_FOOTER = (
    "Проверяй точные условия, ограничения и статус перед запуском нового опыта."
)
