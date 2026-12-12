"""Растровая оценка соответствия фасада текстовому описанию через VQAScore (gf#400, gf#575).

Обёртка над открытой моделью Lin et al. (ECCV 2024, `t2v_metrics`, по умолчанию `clip-flant5-xl`)
для сопоставления векторной метрики `prompt.py` с растровым VQAScore на рендерах фасадов.
Пакет `t2v_metrics` импортируется лениво при первом вызове; для детерминированных юнит-тестов
без GPU и скачивания весов в конструктор `VQAScorer` передаётся `scorer_fn`.
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

DEFAULT_VQA_MODEL = "clip-flant5-xl"


class VQAScoreResult(NamedTuple):
    """Результат растровой оценки VQAScore для одной пары (изображение, промпт)."""

    score: float
    prompt: str
    model: str


class VQAScorer:
    """Оценщик соответствия изображения фасада текстовому описанию (VQAScore)."""

    def __init__(
        self,
        model_name: str = DEFAULT_VQA_MODEL,
        scorer_fn: Callable[[Path, str], float] | None = None,
    ) -> None:
        self.model_name = model_name
        self._scorer_fn = scorer_fn

    @staticmethod
    def format_vqa_prompt(prompt: str) -> str:
        """Собрать стандартный вопрос VQAScore формата yes/no для чертежа фасада."""
        return f'Does this architectural facade drawing show "{prompt}"? Please answer yes or no.'

    def score_image(self, image_path: Path, prompt: str) -> VQAScoreResult:
        """Оценить соответствие одного растрового фасада `image_path` промпту `prompt`."""
        backend = self._load_backend()
        question = self.format_vqa_prompt(prompt)
        raw = float(backend(image_path, question))
        clamped = max(0.0, min(1.0, raw))
        return VQAScoreResult(score=round(clamped, 4), prompt=prompt, model=self.model_name)

    def score_batch(self, pairs: Sequence[tuple[Path, str]]) -> list[VQAScoreResult]:
        """Оценить батч пар `(image_path, prompt)` и вернуть список `VQAScoreResult`."""
        return [self.score_image(path, prompt) for path, prompt in pairs]

    def _load_backend(self) -> Callable[[Path, str], float]:
        if self._scorer_fn is not None:
            return self._scorer_fn
        try:
            import t2v_metrics  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                "Для растровой оценки VQAScore требуется пакет `t2v_metrics` "
                "(установка: `pip install t2v-metrics`)."
            ) from exc

        model = t2v_metrics.VQAScore(model=self.model_name)

        def _score(image_path: Path, question: str) -> float:
            raw = model(images=[str(image_path)], texts=[question])
            return float(raw.item() if hasattr(raw, "item") else raw[0])

        self._scorer_fn = _score
        return _score
