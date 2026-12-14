"""API листа АР в смотрелке (gf#535): полный чертёж A3 и векторный PDF прогона.

Лист собирает `render/sheet_ar.py` тем же `render/`, что и на выходе, PDF печатает
`render/pdf.py` системным Chrome. Резолвер прогона и листа приходит из `app.py` — здесь нет
своих правил поиска папки прогона.
"""

from collections.abc import Callable

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from genfacade.config import Config
from genfacade.render.pdf import svg_to_pdf
from genfacade.render.sheet_ar import sheet_ar_svg
from genfacade.schema import FacadeSheet, Refusal, Refused, refusal_record


def register(app: FastAPI, cfg: Config, load_sheet: Callable[[str], FacadeSheet]) -> None:
    """GET /api/runs/{run_id}/ar.svg и /sheet.pdf; `load_sheet` — лист прогона
    или отказ NO_SHEET."""

    @app.get("/api/runs/{run_id}/ar.svg", response_class=Response)
    def ar_svg(run_id: str) -> Response:
        svg = sheet_ar_svg(load_sheet(run_id), cfg, run_id)
        return Response(svg, media_type="image/svg+xml; charset=utf-8")

    @app.get("/api/runs/{run_id}/sheet.pdf", response_class=Response)
    def sheet_pdf(run_id: str) -> Response:
        svg = sheet_ar_svg(load_sheet(run_id), cfg, run_id)
        try:
            data = svg_to_pdf(svg)
        except Refused as e:
            status = 503 if e.code is Refusal.NO_PDF_BROWSER else 500
            raise HTTPException(status, refusal_record(e.code, str(e))) from e
        head = {"Content-Disposition": f'attachment; filename="{run_id}-ar.pdf"'}
        return Response(data, media_type="application/pdf", headers=head)
