"""Участок в локальных метрах. GeoJSON Feature содержит одно наружное кольцо."""

import json

from pydantic import Field
from shapely import Polygon

from lume import contracts
from lume.ingest.models import InputRefusal, finite


class SiteFields(contracts.SiteIR):
    site_id: str = "site"
    provenance: contracts.SiteProvenance = contracts.SiteProvenance.GEOJSON_EXPLICIT
    street_red_line: tuple[contracts.Point2D, ...] = ()
    fence_segments: tuple[contracts.Point2D, ...] = ()
    street_setback_m: float = Field(default=0, ge=0)
    neighbor_setback_m: float = Field(default=0, ge=0)
    lat_deg: float = Field(default=0, ge=-90, le=90)
    lon_deg: float = Field(default=0, ge=-180, le=180)
    north_azimuth_deg: float = 0
    terrain_samples: tuple[contracts.Point3D, ...] = ()
    neighbors: tuple[contracts.NeighborMassing, ...] = ()
    trees: tuple[contracts.TreeObstacle, ...] = ()
    view_zones: tuple[contracts.ViewZone, ...] = ()


def _parcel(data: dict) -> SiteFields:
    if data.get("type") == "Feature":
        geometry = data["geometry"]
        (ring,) = geometry["coordinates"]
        if geometry["type"] != "Polygon" or ring[0] != ring[-1]:
            raise ValueError("Незамкнутое кольцо GeoJSON")
        data = dict(
            data.get("properties", {}), parcel_polygon=[dict(x=x, y=y) for x, y in ring[:-1]]
        )
    site = SiteFields.model_validate(data)
    parcel = Polygon([(p.x, p.y) for p in site.parcel_polygon])
    if (
        not parcel.is_valid
        or not parcel.area
        or site.provenance is not contracts.SiteProvenance.GEOJSON_EXPLICIT
    ):
        raise ValueError("Некорректный участок")
    return site


def ingest_site(raw_payload: bytes | None = None) -> contracts.SiteIR | InputRefusal:
    try:
        if raw_payload is None:
            site = SiteFields(
                parcel_polygon=(), provenance=contracts.SiteProvenance.ASSUMED_FLAT_FREE
            )
        else:
            site = _parcel(json.loads(raw_payload, parse_constant=finite, parse_float=finite))
        return contracts.SiteIR.model_validate(site.model_dump())
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
        return InputRefusal(code=contracts.RefusalCode.INVALID_SITE, reason=str(error))
