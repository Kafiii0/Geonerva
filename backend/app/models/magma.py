from datetime import datetime
from pydantic import BaseModel, Field


OFFICIAL_DISCLAIMER = "Sumber: MAGMA Indonesia, PVMBG (bukan kanal peringatan resmi PVMBG)."


class MagmaStatusResponse(BaseModel):
    source: str = "MAGMA Indonesia, PVMBG"
    volcano_code: str
    volcano_name: str
    province: str = ""
    alert_level: str
    alert_rank: int = 1
    latitude: float | None = None
    longitude: float | None = None
    summary: str
    visual_other: str | None = None
    climatology_summary: str | None = None
    elevation_m: float | None = None
    reporter_name: str | None = None
    seismic_items: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    hazard_radius_km: float | None = None
    report_period: str = ""
    report_url: str | None = None
    photo_url: str | None = None
    published_at: datetime | None = None
    fetched_at: datetime
    stale: bool = False
    is_simulation_fallback: bool = False
    disclaimer: str = OFFICIAL_DISCLAIMER
    raw_reference_id: str | None = None


class VolcanoDirectoryItem(BaseModel):
    volcano_code: str
    volcano_name: str
    province: str
    alert_level: str
    alert_rank: int
    latitude: float | None = None
    longitude: float | None = None
    report_url: str
    fetched_at: datetime


class VolcanoDirectoryResponse(BaseModel):
    source: str = "MAGMA Indonesia, PVMBG"
    total_count: int
    counts_by_level: dict[str, int]
    fetched_at: datetime
    stale: bool = False
    volcanoes: list[VolcanoDirectoryItem]
