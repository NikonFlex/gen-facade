"""Граница декодирования. Некорректный вход возвращается до вызова поиска."""

import json
from xml.parsers.expat import ExpatError

from shapely.errors import GEOSException

from lume.contracts import InputFormat, PlanIR, PlanMode, RefusalCode
from lume.ingest.mesh import mesh_plan
from lume.ingest.models import InputRefusal, MetricPlan, PlanInput, PlanOptions, finite
from lume.ingest.normalize import normalize
from lume.ingest.pixels import pixel_plan

_DEFAULTS = PlanOptions()


def ingest_plan_input(
    raw_payload: bytes, input_format: InputFormat, mode: PlanMode, options: PlanOptions = _DEFAULTS
) -> PlanInput | InputRefusal:
    try:
        matrix = None
        if input_format is InputFormat.METRIC_JSON:
            data = MetricPlan.model_validate(
                json.loads(raw_payload, parse_constant=finite, parse_float=finite)
            )
        elif input_format is InputFormat.OBJ_3D:
            data, matrix = mesh_plan(raw_payload, options)
        else:
            data = pixel_plan(raw_payload, input_format is InputFormat.RASTER_PX, options)
        return normalize(data, (input_format, matrix), mode, options)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ExpatError,
        OSError,
        GEOSException,
        ImportError,
        ArithmeticError,
    ) as error:
        return InputRefusal(code=RefusalCode.INVALID_PLAN, reason=str(error))


def ingest_plan(
    raw_payload: bytes, input_format: InputFormat, mode: PlanMode, options: PlanOptions = _DEFAULTS
) -> PlanIR | InputRefusal:
    result = ingest_plan_input(raw_payload, input_format, mode, options)
    return result.plan if isinstance(result, PlanInput) else result
