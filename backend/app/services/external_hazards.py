from __future__ import annotations

import asyncio
import csv
import io
import math
from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import BaseModel, Field


class EarthquakeItem(BaseModel):
    occurred_at: str
    magnitude: float
    depth_km: str
    region: str
    potential: str
    felt_mmi: str | None = None
    coordinates: tuple[float, float] | None = None
    distance_to_merapi_km: float | None = None
    shakemap_url: str | None = None


class BmkgEarthquakeResponse(BaseModel):
    source: str = "BMKG (Badan Meteorologi, Klimatologi, dan Geofisika)"
    fetched_at: datetime
    stale: bool = False
    is_fallback: bool = False
    latest_quake: EarthquakeItem | None = None
    felt_quakes: list[EarthquakeItem] = Field(default_factory=list)


class MerapiWeatherResponse(BaseModel):
    source: str = "Open-Meteo (Data Meteorologi Terbuka)"
    fetched_at: datetime
    stale: bool = False
    is_fallback: bool = False
    latitude: float
    longitude: float
    wind_speed_kmh: float | None = None
    wind_direction_deg: float | None = None
    wind_direction_cardinal: str | None = None
    precipitation_mm: float | None = None
    temperature_c: float | None = None
    note: str = (
        "Konteks arah angin dan curah hujan di sekitar Merapi untuk kewaspadaan sekunder "
        "(sebaran abu/lahar hujan), bukan prakiraan resmi PVMBG."
    )


class FirmsHotspotItem(BaseModel):
    latitude: float
    longitude: float
    bright_ti4_k: float
    frp_mw: float
    acq_date: str
    acq_time: str
    confidence: str
    distance_km: float | None = None


class NasaFirmsResponse(BaseModel):
    source: str = "NASA FIRMS (VIIRS NOAA-20 375m)"
    fetched_at: datetime
    stale: bool = False
    configured: bool = True
    total_indonesia_count: int = 0
    nearby_count: int = 0
    max_frp_nearby_mw: float | None = None
    hotspots: list[FirmsHotspotItem] = Field(default_factory=list)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 1)


def _deg_to_cardinal(deg: float | None) -> str | None:
    if deg is None:
        return None
    dirs = ["Utara", "Timur Laut", "Timur", "Tenggara", "Selatan", "Barat Daya", "Barat", "Barat Laut"]
    idx = int((deg + 22.5) // 45.0) % 8
    return dirs[idx]


def _parse_bmkg_coords(raw: str | None) -> tuple[float, float] | None:
    if not raw or "," not in raw:
        return None
    try:
        lat_s, lon_s = raw.split(",", 1)
        return float(lat_s.strip()), float(lon_s.strip())
    except ValueError:
        return None


def _parse_quake(item: dict[str, Any], merapi_lat: float, merapi_lon: float) -> EarthquakeItem:
    coords = _parse_bmkg_coords(item.get("Coordinates"))
    dist = _haversine_km(merapi_lat, merapi_lon, coords[0], coords[1]) if coords else None
    shakemap = item.get("Shakemap")
    return EarthquakeItem(
        occurred_at=f"{item.get('Tanggal', '')} {item.get('Jam', '')}".strip(),
        magnitude=float(item.get("Magnitude") or 0.0),
        depth_km=str(item.get("Kedalaman") or "-"),
        region=str(item.get("Wilayah") or "-"),
        potential=str(item.get("Potensi") or "-"),
        felt_mmi=item.get("Dirasakan"),
        coordinates=coords,
        distance_to_merapi_km=dist,
        shakemap_url=f"https://static.bmkg.go.id/{shakemap}" if shakemap else None,
    )


class ExternalHazardService:
    """Mengambil data terbuka BMKG (gempa) dan Open-Meteo (angin/hujan Merapi) dengan cache."""

    BMKG_AUTO_URL = "https://data.bmkg.go.id/DataMKG/TEWS/autogempa.json"
    BMKG_FELT_URL = "https://data.bmkg.go.id/DataMKG/TEWS/gempadirasakan.json"
    OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
    NASA_FIRMS_BASE = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"

    def __init__(
        self,
        merapi_lat: float = -7.5407,
        merapi_lon: float = 110.4457,
        cache_ttl_seconds: int = 120,
        firms_map_key: str = "",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.merapi_lat = merapi_lat
        self.merapi_lon = merapi_lon
        self.cache_ttl_seconds = cache_ttl_seconds
        self.firms_map_key = firms_map_key
        self._http_client = http_client
        self._bmkg_cache: BmkgEarthquakeResponse | None = None
        self._weather_cache: MerapiWeatherResponse | None = None
        self._firms_raw_cache: tuple[datetime, list[FirmsHotspotItem]] | None = None
        self._lock = asyncio.Lock()

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    async def get_bmkg_earthquakes(self, force_refresh: bool = False) -> BmkgEarthquakeResponse:
        async with self._lock:
            now = self._now()
            if (
                not force_refresh
                and self._bmkg_cache is not None
                and (now - self._bmkg_cache.fetched_at).total_seconds() <= self.cache_ttl_seconds
            ):
                return self._bmkg_cache

            try:
                if self._http_client is not None:
                    auto_res, felt_res = await asyncio.gather(
                        self._http_client.get(self.BMKG_AUTO_URL),
                        self._http_client.get(self.BMKG_FELT_URL),
                    )
                else:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        auto_res, felt_res = await asyncio.gather(
                            client.get(self.BMKG_AUTO_URL),
                            client.get(self.BMKG_FELT_URL),
                        )

                auto_res.raise_for_status()
                felt_res.raise_for_status()

                auto_item = auto_res.json().get("Infogempa", {}).get("gempa", {})
                felt_raw = felt_res.json().get("Infogempa", {}).get("gempa", [])
                if isinstance(felt_raw, dict):
                    felt_raw = [felt_raw]

                latest = _parse_quake(auto_item, self.merapi_lat, self.merapi_lon) if auto_item else None
                felt_list = [
                    _parse_quake(q, self.merapi_lat, self.merapi_lon)
                    for q in felt_raw[:5]
                ]

                result = BmkgEarthquakeResponse(
                    fetched_at=now,
                    stale=False,
                    is_fallback=False,
                    latest_quake=latest,
                    felt_quakes=felt_list,
                )
                self._bmkg_cache = result
                return result
            except Exception:
                if self._bmkg_cache is not None:
                    return self._bmkg_cache.model_copy(update={"stale": True})
                return BmkgEarthquakeResponse(
                    fetched_at=now,
                    stale=True,
                    is_fallback=True,
                    latest_quake=None,
                    felt_quakes=[],
                )

    async def get_merapi_weather(
        self,
        force_refresh: bool = False,
        lat: float | None = None,
        lon: float | None = None,
    ) -> MerapiWeatherResponse:
        target_lat = lat if lat is not None else self.merapi_lat
        target_lon = lon if lon is not None else self.merapi_lon
        async with self._lock:
            now = self._now()
            if (
                not force_refresh
                and self._weather_cache is not None
                and abs(self._weather_cache.latitude - target_lat) < 1e-3
                and abs(self._weather_cache.longitude - target_lon) < 1e-3
                and (now - self._weather_cache.fetched_at).total_seconds() <= self.cache_ttl_seconds
            ):
                return self._weather_cache

            params = {
                "latitude": target_lat,
                "longitude": target_lon,
                "current": "temperature_2m,precipitation,wind_speed_10m,wind_direction_10m",
                "timezone": "Asia/Jakarta",
            }
            try:
                if self._http_client is not None:
                    res = await self._http_client.get(self.OPEN_METEO_URL, params=params)
                else:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        res = await client.get(self.OPEN_METEO_URL, params=params)
                res.raise_for_status()
                current = res.json().get("current", {})
                wind_deg = current.get("wind_direction_10m")
                wind_deg_f = float(wind_deg) if wind_deg is not None else None
                result = MerapiWeatherResponse(
                    fetched_at=now,
                    stale=False,
                    is_fallback=False,
                    latitude=target_lat,
                    longitude=target_lon,
                    wind_speed_kmh=float(current["wind_speed_10m"])
                    if current.get("wind_speed_10m") is not None
                    else None,
                    wind_direction_deg=wind_deg_f,
                    wind_direction_cardinal=_deg_to_cardinal(wind_deg_f),
                    precipitation_mm=float(current["precipitation"])
                    if current.get("precipitation") is not None
                    else None,
                    temperature_c=float(current["temperature_2m"])
                    if current.get("temperature_2m") is not None
                    else None,
                )
                self._weather_cache = result
                return result
            except Exception:
                if self._weather_cache is not None:
                    return self._weather_cache.model_copy(update={"stale": True})
                return MerapiWeatherResponse(
                    fetched_at=now,
                    stale=True,
                    is_fallback=True,
                    latitude=self.merapi_lat,
                    longitude=self.merapi_lon,
                )

    async def get_firms_hotspots(
        self,
        lat: float | None = None,
        lon: float | None = None,
        radius_km: float = 25.0,
        force_refresh: bool = False,
    ) -> NasaFirmsResponse:
        now = self._now()
        if not self.firms_map_key.strip():
            return NasaFirmsResponse(
                fetched_at=now,
                stale=True,
                configured=False,
            )

        async with self._lock:
            items: list[FirmsHotspotItem] | None = None
            stale = False

            if (
                not force_refresh
                and self._firms_raw_cache is not None
                and (now - self._firms_raw_cache[0]).total_seconds() <= 300
            ):
                items = self._firms_raw_cache[1]
            else:
                urls = [
                    f"{self.NASA_FIRMS_BASE}/{self.firms_map_key}/VIIRS_NOAA20_NRT/95,-11,141,6/2",
                    f"{self.NASA_FIRMS_BASE}/{self.firms_map_key}/VIIRS_SNPP_NRT/95,-11,141,6/2",
                ]
                try:
                    if self._http_client is not None:
                        responses = await asyncio.gather(
                            *(self._http_client.get(u) for u in urls)
                        )
                    else:
                        async with httpx.AsyncClient(timeout=12.0) as client:
                            responses = await asyncio.gather(*(client.get(u) for u in urls))

                    parsed: list[FirmsHotspotItem] = []
                    seen_keys: set[tuple[float, float, str, str]] = set()
                    for res in responses:
                        if res.status_code != 200:
                            continue
                        reader = csv.DictReader(io.StringIO(res.text))
                        for row in reader:
                            try:
                                lat_v = round(float(row["latitude"]), 4)
                                lon_v = round(float(row["longitude"]), 4)
                                acq_d = str(row.get("acq_date") or "")
                                acq_t = str(row.get("acq_time") or "").zfill(4)
                                key = (lat_v, lon_v, acq_d, acq_t)
                                if key in seen_keys:
                                    continue
                                seen_keys.add(key)
                                parsed.append(
                                    FirmsHotspotItem(
                                        latitude=float(row["latitude"]),
                                        longitude=float(row["longitude"]),
                                        bright_ti4_k=float(row.get("bright_ti4") or 0.0),
                                        frp_mw=float(row.get("frp") or 0.0),
                                        acq_date=acq_d,
                                        acq_time=acq_t,
                                        confidence=str(row.get("confidence") or ""),
                                    )
                                )
                            except (KeyError, ValueError):
                                continue
                    parsed.sort(key=lambda x: x.frp_mw, reverse=True)
                    self._firms_raw_cache = (now, parsed)
                    items = parsed
                except Exception:
                    if self._firms_raw_cache is not None:
                        items = self._firms_raw_cache[1]
                        stale = True
                    else:
                        return NasaFirmsResponse(fetched_at=now, stale=True, configured=True)

            total_count = len(items)
            nearby: list[FirmsHotspotItem] = []
            if lat is not None and lon is not None:
                for item in items:
                    dist = _haversine_km(lat, lon, item.latitude, item.longitude)
                    if dist <= radius_km:
                        nearby.append(item.model_copy(update={"distance_km": dist}))
                nearby.sort(key=lambda x: x.distance_km or 999.0)

            display_list = (nearby + [it for it in items if it not in nearby])[:200]
            max_frp = max((n.frp_mw for n in nearby), default=None)

            return NasaFirmsResponse(
                fetched_at=now,
                stale=stale,
                configured=True,
                total_indonesia_count=total_count,
                nearby_count=len(nearby),
                max_frp_nearby_mw=round(max_frp, 1) if max_frp is not None else None,
                hotspots=display_list,
            )
