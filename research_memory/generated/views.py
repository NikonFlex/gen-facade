"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

TOPICS = [{'id': 'architecture', 'label': 'Архитектура'},
 {'id': 'palette', 'label': 'Цвет и палитра'},
 {'id': 'data', 'label': 'Данные и выборки'},
 {'id': 'models', 'label': 'Модели'},
 {'id': 'algorithms', 'label': 'Алгоритмы'},
 {'id': 'evaluation', 'label': 'Оценка и метрики'},
 {'id': 'novelty', 'label': 'Научная новизна'}]

VIEW_COLUMNS: tuple[str, ...] = ('topic',
 'label',
 'synthetic_count',
 'real_count',
 'norm_count',
 'literature_count',
 'open_questions',
 'priority',
 'priority_reason',
 'sources')
