"""Метрики оценки (`evaluation: Пять групп метрик`, gf#16): папка листов фасадов → таблица.

    measures.py   — величины стены и дома: структура, признаки разнообразия, SVD, описание
    table.py      — строка таблицы на папку и вся таблица: genfacade metrics
    blind_density.py — плотность окон на стену по длине, этажу и стороне (gf#270)
    calibrate.py  — эталон генератора против подмен: genfacade calibrate
    color_harmony.py — HEX ↔ OKLCH / CIELAB и балл согласованности палитры (gf#510)
    novelty.py    — новизна и проверка на запоминание обучающей выборки (gf#571)
    step1_eval.py — оценка моделей шага 1: JSON, fidelity, hallucination, multi-turn (gf#575)
    vqascore.py   — растровая оценка соответствия промпту через VQAScore (gf#400, gf#575)

Без torch: метрики считаются и на папках, которые выгрузил `genfacade eval` на другой машине.
"""

from genfacade.metrics.color_harmony import score

__all__ = ["score"]
