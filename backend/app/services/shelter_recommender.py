from __future__ import annotations

import asyncio
import math

import httpx
from pydantic import BaseModel, Field

from app.services.live_route import OSRM_BASE_URL, _haversine_km, _offset_lat_lon, _reverse_place_name


class ShelterRecommendRequest(BaseModel):
    volcano_code: str = Field(min_length=1, max_length=64)
    estimated_evacuees: int = Field(default=1000, ge=50, le=100000)


class RecommendedShelterSite(BaseModel):
    site_id: str
    place_name: str
    road_name: str
    latitude: float
    longitude: float
    distance_from_summit_km: float
    travel_time_from_slope_min: float | None = None
    wind_safe: bool
    suggested_capacity: int
    reasons: list[str]


class ShelterRecommendResponse(BaseModel):
    volcano_code: str
    volcano_name: str
    estimated_evacuees: int
    sites: list[RecommendedShelterSite]
    note: str = (
        "Rekomendasi awal berdasarkan jarak aman, arah angin, dan akses jalan OSM. "
        "Kapasitas aktual perlu dikonfirmasi BPBD dan data penduduk setempat."
    )


def _angle_diff_deg(a: float, b: float) -> float:
    diff = abs(a - b) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


async def recommend_shelter_sites(
    volcano_code: str,
    volcano_name: str,
    volcano_lat: float,
    volcano_lon: float,
    hazard_radius_km: float | None,
    wind_from_deg: float | None,
    estimated_evacuees: int,
) -> ShelterRecommendResponse:
    safe_dist_km = max((hazard_radius_km or 4.0) + 4.5, 9.0)
    downwind_deg = ((wind_from_deg + 180.0) % 360.0) if wind_from_deg is not None else None
    slope_lat, slope_lon = _offset_lat_lon(volcano_lat, volcano_lon, max(2.5, (hazard_radius_km or 4.0) * 0.7), 180)

    directions = [
        ("Utara", 0),
        ("Timur Laut", 45),
        ("Timur", 90),
        ("Tenggara", 135),
        ("Selatan", 180),
        ("Barat Daya", 225),
        ("Barat", 270),
        ("Barat Laut", 315),
    ]
    target_sites = max(1, min(len(directions), math.ceil(estimated_evacuees / 400)))

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Snap titik lereng untuk estimasi waktu tempuh
        slope_coords = (slope_lon, slope_lat)
        try:
            s_res = await client.get(
                f"{OSRM_BASE_URL}/nearest/v1/driving/{slope_lon},{slope_lat}",
                params={"number": 1},
            )
            if s_res.status_code == 200:
                slope_coords = tuple(s_res.json()["waypoints"][0]["location"])  # type: ignore[assignment]
        except Exception:
            pass

        sem = asyncio.Semaphore(6)

        async def eval_dir(dir_name: str, deg: float):
            async with sem:
                c_lat, c_lon = _offset_lat_lon(volcano_lat, volcano_lon, safe_dist_km, deg)
                try:
                    n_res = await client.get(
                        f"{OSRM_BASE_URL}/nearest/v1/driving/{c_lon},{c_lat}",
                        params={"number": 1},
                    )
                    n_res.raise_for_status()
                    wp = n_res.json()["waypoints"][0]
                    t_lon, t_lat = wp["location"]
                    snap_gap = _haversine_km(c_lat, c_lon, t_lat, t_lon)
                    if snap_gap > 12.0:
                        return None

                    dist_summit = round(_haversine_km(volcano_lat, volcano_lon, t_lat, t_lon), 1)
                    if dist_summit <= (hazard_radius_km or 3.0) + 1.0:
                        return None

                    road_name = str(wp.get("name") or "").strip()
                    if not road_name:
                        return None
                    travel_min: float | None = None
                    try:
                        r_res = await client.get(
                            f"{OSRM_BASE_URL}/route/v1/driving/{slope_coords[0]},{slope_coords[1]};{t_lon},{t_lat}",
                            params={"overview": "false"},
                        )
                        if r_res.status_code == 200:
                            routes = r_res.json().get("routes", [])
                            if routes:
                                travel_min = round(float(routes[0]["duration"]) / 60.0, 1)
                    except Exception:
                        pass

                    place = await _reverse_place_name(client, t_lat, t_lon)
                    wind_safe = True
                    if downwind_deg is not None and _angle_diff_deg(deg, downwind_deg) <= 40.0:
                        wind_safe = False

                    reasons = [
                        f"Berada {dist_summit} km dari puncak (di luar radius bahaya {hazard_radius_km or 4} km).",
                        "Posisi tidak searah tiupan angin saat ini (lebih aman dari sebaran abu)."
                        if wind_safe
                        else "Searah tiupan angin saat ini; perlu ruang tertutup/filter abu.",
                        f"Terhubung ke {road_name}"
                        + (f" (estimasi {travel_min} menit dari lereng)." if travel_min is not None else "."),
                    ]

                    return {
                        "dir_name": dir_name,
                        "place_name": place or f"Sektor {dir_name} {volcano_name}",
                        "road_name": road_name,
                        "lat": t_lat,
                        "lon": t_lon,
                        "dist_summit": dist_summit,
                        "travel_min": travel_min,
                        "wind_safe": wind_safe,
                        "reasons": reasons,
                    }
                except Exception:
                    return None

        raw = await asyncio.gather(*(eval_dir(dn, dg) for dn, dg in directions))
        valid = [x for x in raw if x is not None]
        valid.sort(key=lambda x: (not x["wind_safe"], x["travel_min"] if x["travel_min"] is not None else 999.0))
        selected = valid[:target_sites]

        sites: list[RecommendedShelterSite] = []
        if selected:
            base_cap = estimated_evacuees // len(selected)
            rem = estimated_evacuees % len(selected)
            for idx, item in enumerate(selected):
                cap = base_cap + (1 if idx < rem else 0)
                sites.append(
                    RecommendedShelterSite(
                        site_id=f"REC-{volcano_code}-{idx + 1}",
                        place_name=item["place_name"],
                        road_name=item["road_name"],
                        latitude=item["lat"],
                        longitude=item["lon"],
                        distance_from_summit_km=item["dist_summit"],
                        travel_time_from_slope_min=item["travel_min"],
                        wind_safe=item["wind_safe"],
                        suggested_capacity=cap,
                        reasons=item["reasons"],
                    )
                )

        return ShelterRecommendResponse(
            volcano_code=volcano_code,
            volcano_name=volcano_name,
            estimated_evacuees=estimated_evacuees,
            sites=sites,
        )
