from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from html import unescape
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import Settings
from app.services.magma_client import MagmaService


def _clean_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", unescape(text)).strip()


class VenSummary(BaseModel):
    volcano_code: str
    volcano_name: str
    alert_level: str
    datetime_local: str
    photo_url: str | None = None


class VonaSummary(BaseModel):
    volcano_name: str
    color_code: str
    issued_utc: str
    summary: str


class GroundMovementSummary(BaseModel):
    title: str
    datetime_local: str


class MagmaEarthquakeSummary(BaseModel):
    title: str
    summary: str


class PressReleaseItem(BaseModel):
    title: str
    letter_number: str
    date: str
    volcano_name: str | None = None


class MagmaFeedResponse(BaseModel):
    fetched_at: datetime
    stale: bool = False
    ven: VenSummary | None = None
    vona: VonaSummary | None = None
    ground_movement: GroundMovementSummary | None = None
    earthquake: MagmaEarthquakeSummary | None = None
    press_releases: list[PressReleaseItem] = Field(default_factory=list)


class LocationAwarenessResponse(BaseModel):
    latitude: float
    longitude: float
    province: str = ""
    city: str = ""
    volcano_zone_name: str | None = None
    volcano_zone_remark: str | None = None
    ground_movement_level: str | None = None
    ground_movement_desc: str | None = None


class MagmaHubService:
    """Mengambil feed multibencana resmi MAGMA v2 (VEN, VONA, Gerakan Tanah, Gempa, Press Release) dan cek lokasi."""

    def __init__(self, settings: Settings, magma_service: MagmaService) -> None:
        self.settings = settings
        self.magma_service = magma_service
        self._feed_cache: MagmaFeedResponse | None = None
        self._wms_cache: dict[str, tuple[datetime, bytes]] = {}
        self._lock = asyncio.Lock()

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    async def get_feed(self, force_refresh: bool = False) -> MagmaFeedResponse:
        now = self._now()
        async with self._lock:
            if (
                not force_refresh
                and self._feed_cache is not None
                and (now - self._feed_cache.fetched_at).total_seconds() <= 120
            ):
                return self._feed_cache

            base = self.settings.magma_api_base_url.rstrip("/")
            if not base:
                return MagmaFeedResponse(fetched_at=now, stale=True)

            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    token = await self.magma_service._ensure_bearer_token(client, now)
                    headers = {"Authorization": f"Bearer {token}"} if token else {}

                    urls = [
                        f"{base}/api/v2/volcano/ven/latest",
                        f"{base}/api/v2/volcano/vona/latest",
                        f"{base}/api/v2/ground-movement/latest",
                        f"{base}/api/v2/earthquake-tsunami/latest",
                        f"{base}/api/v2/press-release?page=1&limit=4",
                    ]
                    responses = await asyncio.gather(
                        *(client.get(u, headers=headers) for u in urls),
                        return_exceptions=True,
                    )

                ven = None
                if isinstance(responses[0], httpx.Response) and responses[0].status_code == 200:
                    d = responses[0].json().get("data") or {}
                    if d:
                        ven = VenSummary(
                            volcano_code=str(d.get("code_ga") or ""),
                            volcano_name=str(d.get("nama_gunung_api") or ""),
                            alert_level=str(d.get("tingkat_aktivitas") or ""),
                            datetime_local=f"{d.get('local_datetime') or ''} {d.get('time_zone') or ''}".strip(),
                            photo_url=str(d.get("foto") or "") or None,
                        )

                vona = None
                if isinstance(responses[1], httpx.Response) and responses[1].status_code == 200:
                    d = responses[1].json().get("data") or {}
                    if d:
                        vona = VonaSummary(
                            volcano_name=str(d.get("volcano") or ""),
                            color_code=str(d.get("cu_code") or ""),
                            issued_utc=str(d.get("issued_utc") or d.get("issued") or ""),
                            summary=str(d.get("vas") or ""),
                        )

                ground_movement = None
                if isinstance(responses[2], httpx.Response) and responses[2].status_code == 200:
                    lap = (responses[2].json().get("data") or {}).get("laporan") or {}
                    if lap:
                        ground_movement = GroundMovementSummary(
                            title=str(lap.get("judul") or ""),
                            datetime_local=f"{lap.get('local_date') or ''} {lap.get('time_zone') or ''}".strip(),
                        )

                earthquake = None
                if isinstance(responses[3], httpx.Response) and responses[3].status_code == 200:
                    d = responses[3].json().get("data") or {}
                    if d:
                        desc = _clean_html(d.get("deskripsi"))
                        earthquake = MagmaEarthquakeSummary(
                            title=str(d.get("judul") or ""),
                            summary=desc[:240] + ("..." if len(desc) > 240 else ""),
                        )

                press_releases: list[PressReleaseItem] = []
                if isinstance(responses[4], httpx.Response) and responses[4].status_code == 200:
                    rows = responses[4].json().get("data") or []
                    for row in rows[:4]:
                        vol = row.get("volcano") or {}
                        press_releases.append(
                            PressReleaseItem(
                                title=str(row.get("title") or ""),
                                letter_number=str(row.get("letter_number") or ""),
                                date=str(row.get("date") or "")[:10],
                                volcano_name=vol.get("name"),
                            )
                        )

                feed = MagmaFeedResponse(
                    fetched_at=now,
                    stale=False,
                    ven=ven,
                    vona=vona,
                    ground_movement=ground_movement,
                    earthquake=earthquake,
                    press_releases=press_releases,
                )
                self._feed_cache = feed
                return feed
            except Exception:
                if self._feed_cache is not None:
                    return self._feed_cache.model_copy(update={"stale": True})
                return MagmaFeedResponse(fetched_at=now, stale=True)

    async def check_location(self, lat: float, lon: float) -> LocationAwarenessResponse:
        base = self.settings.magma_api_base_url.rstrip("/")
        if not base:
            return LocationAwarenessResponse(latitude=lat, longitude=lon)

        now = self._now()
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                token = await self.magma_service._ensure_bearer_token(client, now)
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                res = await client.get(
                    f"{base}/api/public/geohazard/my-location",
                    params={"lat": lat, "lng": lon},
                    headers=headers,
                )
                res.raise_for_status()
                d: dict[str, Any] = res.json().get("data") or {}
                vol = d.get("volcano") or {}
                gm = d.get("ground_movement") or {}
                return LocationAwarenessResponse(
                    latitude=lat,
                    longitude=lon,
                    province=str(d.get("provinsi") or ""),
                    city=str(d.get("kab_kota") or ""),
                    volcano_zone_name=vol.get("namobj"),
                    volcano_zone_remark=vol.get("remark"),
                    ground_movement_level=gm.get("unsur"),
                    ground_movement_desc=gm.get("keterangan"),
                )
        except Exception:
            return LocationAwarenessResponse(latitude=lat, longitude=lon)

    async def get_wms_tile(
        self,
        layers: str,
        bbox: str,
        width: int = 256,
        height: int = 256,
    ) -> bytes | None:
        base = self.settings.magma_api_base_url.rstrip("/")
        if not base or not layers or not bbox:
            return None

        now = self._now()
        cache_key = f"{layers}|{bbox}|{width}x{height}"
        cached = self._wms_cache.get(cache_key)
        if cached and (now - cached[0]).total_seconds() <= 1800:
            return cached[1]

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                token = await self.magma_service._ensure_bearer_token(client, now)
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                res = await client.get(
                    f"{base}/api/public/geohazard/map-layer/wms",
                    params={
                        "service": "WMS",
                        "request": "GetMap",
                        "layers": layers,
                        "styles": "",
                        "format": "image/png",
                        "transparent": "true",
                        "version": "1.1.1",
                        "tiled": "true",
                        "width": str(width),
                        "height": str(height),
                        "srs": "EPSG:3857",
                        "bbox": bbox,
                    },
                    headers=headers,
                )
                if res.status_code == 200 and "image/png" in res.headers.get("content-type", ""):
                    if len(self._wms_cache) >= 400:
                        oldest_key = next(iter(self._wms_cache))
                        self._wms_cache.pop(oldest_key, None)
                    self._wms_cache[cache_key] = (now, res.content)
                    return res.content
        except Exception:
            return None
        return None
