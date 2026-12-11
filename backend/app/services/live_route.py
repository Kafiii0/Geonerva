from __future__ import annotations

import asyncio
import math
from typing import Any

import httpx
from pydantic import BaseModel, Field

OSRM_BASE_URL = "https://router.project-osrm.org"


class CandidateDestination(BaseModel):
    lat: float = Field(ge=-15.0, le=10.0)
    lon: float = Field(ge=90.0, le=145.0)
    label: str = Field(default="Rekomendasi Barak", max_length=120)


class LiveRouteRequest(BaseModel):
    volcano_code: str = Field(min_length=1, max_length=64)
    origin_lat: float = Field(ge=-15.0, le=10.0)
    origin_lon: float = Field(ge=90.0, le=145.0)
    dest_lat: float | None = Field(default=None, ge=-15.0, le=10.0)
    dest_lon: float | None = Field(default=None, ge=90.0, le=145.0)
    destinations: list[CandidateDestination] = Field(default_factory=list)
    exclude_destinations: list[str] = Field(default_factory=list)


class LiveRouteResponse(BaseModel):
    feasible: bool
    reason: str | None = None
    origin_label: str = ""
    destination_label: str = ""
    destination_coords: list[float] | None = None
    distance_m: float = 0.0
    duration_min: float = 0.0
    road_names: list[str] = Field(default_factory=list)
    route_geojson: dict[str, Any] | None = None


def _offset_lat_lon(lat: float, lon: float, km: float, bearing_deg: float) -> tuple[float, float]:
    rad = math.radians(bearing_deg)
    d_lat = (km * math.cos(rad)) / 111.32
    d_lon = (km * math.sin(rad)) / (111.32 * max(0.2, math.cos(math.radians(lat))))
    return round(lat + d_lat, 5), round(lon + d_lon, 5)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


async def _reverse_place_name(client: httpx.AsyncClient, lat: float, lon: float) -> str | None:
    try:
        res = await client.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 14},
            headers={"User-Agent": "GEONERVA-DisasterApp/1.0"},
            timeout=4.0,
        )
        if res.status_code != 200:
            return None
        addr = res.json().get("address", {})
        parts = [
            addr.get("village") or addr.get("suburb") or addr.get("hamlet"),
            addr.get("city") or addr.get("town") or addr.get("county"),
        ]
        clean = ", ".join(str(p) for p in parts if p)
        return clean or None
    except Exception:
        return None


async def compute_live_osrm_route(
    volcano_lat: float,
    volcano_lon: float,
    hazard_radius_km: float | None,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float | None = None,
    dest_lon: float | None = None,
    destinations: list[CandidateDestination] | None = None,
    exclude_destinations: list[str] | None = None,
) -> LiveRouteResponse:
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Snap titik awal ke jalan darat terdekat
        try:
            near_res = await client.get(
                f"{OSRM_BASE_URL}/nearest/v1/driving/{origin_lon},{origin_lat}",
                params={"number": 1},
            )
            near_res.raise_for_status()
            wp = near_res.json()["waypoints"][0]
            snapped_lon, snapped_lat = wp["location"]
            origin_name = wp.get("name") or "Jalan Terdekat"
        except Exception:
            return LiveRouteResponse(
                feasible=False,
                reason="Titik awal tidak terhubung ke jaringan jalan darat.",
            )

        # Jika snap ke jalan terlalu jauh (> 15 km), kemungkinan titik berada di laut/pulau terpencil
        if _haversine_km(origin_lat, origin_lon, snapped_lat, snapped_lon) > 15.0:
            return LiveRouteResponse(
                feasible=False,
                reason="Wilayah ini tidak memiliki jalan darat (pulau/perairan). Gunakan jalur evakuasi laut.",
            )

        origin_dist_km = _haversine_km(volcano_lat, volcano_lon, snapped_lat, snapped_lon)
        min_safe_dist_km = max((hazard_radius_km or 4.0) + 2.0, origin_dist_km + 2.5)
        # Batasi arah keluar berdasarkan vektor menjauhi gunung dari titik awal
        outward_bearing = (
            math.degrees(
                math.atan2(
                    snapped_lon - volcano_lon,
                    snapped_lat - volcano_lat,
                )
            )
            % 360.0
        )

        excluded = {x.strip().lower() for x in (exclude_destinations or []) if x.strip()}
        candidates: list[tuple[float, float, str | None]] = []
        using_explicit_dest = bool(destinations or (dest_lat is not None and dest_lon is not None))
        use_alt_route_index = 0

        if destinations:
            for d in destinations[:6]:
                if d.label.strip().lower() not in excluded:
                    candidates.append((d.lat, d.lon, d.label))
            if not candidates:
                # Jika hanya ada 1 barak dan jalurnya disimulasikan putus, cari rute alternatif OSRM (routes[1])
                # atau titik keluar aman ke arah lain di luar radius bahaya.
                use_alt_route_index = 1
                using_explicit_dest = False
                candidates.append((destinations[0].lat, destinations[0].lon, destinations[0].label))
                for offset_deg in (-45, 45, -90, 90, 135, -135):
                    deg = (outward_bearing + offset_deg) % 360.0
                    c_lat, c_lon = _offset_lat_lon(volcano_lat, volcano_lon, min_safe_dist_km, deg)
                    candidates.append((c_lat, c_lon, None))
        elif dest_lat is not None and dest_lon is not None:
            candidates.append((dest_lat, dest_lon, None))
        else:
            for offset_deg in (0, -35, 35, -70, 70):
                deg = (outward_bearing + offset_deg) % 360.0
                c_lat, c_lon = _offset_lat_lon(volcano_lat, volcano_lon, min_safe_dist_km, deg)
                candidates.append((c_lat, c_lon, None))

        sem = asyncio.Semaphore(6)

        async def try_candidate(c_lat: float, c_lon: float, explicit_label: str | None):
            async with sem:
                try:
                    n_res = await client.get(
                        f"{OSRM_BASE_URL}/nearest/v1/driving/{c_lon},{c_lat}",
                        params={"number": 1},
                    )
                    n_res.raise_for_status()
                    c_wp = n_res.json()["waypoints"][0]
                    t_lon, t_lat = c_wp["location"]
                    dest_dist_km = _haversine_km(volcano_lat, volcano_lon, t_lat, t_lon)
                    if not using_explicit_dest and not explicit_label:
                        if dest_dist_km <= origin_dist_km + 1.0 or dest_dist_km < (hazard_radius_km or 3.0):
                            return None

                    r_res = await client.get(
                        f"{OSRM_BASE_URL}/route/v1/driving/{snapped_lon},{snapped_lat};{t_lon},{t_lat}",
                        params={
                            "overview": "full",
                            "geometries": "geojson",
                            "steps": "true",
                            "alternatives": "true" if use_alt_route_index > 0 else "false",
                        },
                    )
                    r_res.raise_for_status()
                    routes = r_res.json().get("routes", [])
                    if not routes:
                        return None
                    if explicit_label and use_alt_route_index > 0:
                        if len(routes) <= use_alt_route_index:
                            return None
                        rt = routes[use_alt_route_index]
                    else:
                        rt = routes[0]
                    dist_m = float(rt["distance"])
                    if dist_m < 100:
                        return None

                    straight_km = max(0.5, _haversine_km(snapped_lat, snapped_lon, t_lat, t_lon))
                    detour_ratio = (dist_m / 1000.0) / straight_km
                    road_name = str(c_wp.get("name") or "").strip()
                    steps = rt.get("legs", [{}])[0].get("steps", [])
                    names: list[str] = []
                    for st in steps:
                        nm = str(st.get("name") or "").strip()
                        if nm and (not names or names[-1] != nm):
                            names.append(nm)
                    return {
                        "distance": dist_m,
                        "duration": float(rt["duration"]),
                        "detour_ratio": detour_ratio,
                        "has_road_name": bool(road_name),
                        "dest_label": explicit_label or road_name or "Zona Aman",
                        "explicit_label": explicit_label,
                        "dest_coords": [t_lon, t_lat],
                        "geometry": rt["geometry"],
                        "names": names[:6],
                    }
                except Exception:
                    return None

        results = await asyncio.gather(*(try_candidate(la, lo, lb) for la, lo, lb in candidates))
        valid = [res for res in results if res is not None]
        if not valid:
            return LiveRouteResponse(
                feasible=False,
                reason="Tidak ditemukan rute jalan darat menuju titik barak dari lokasi ini.",
            )

        # Prioritaskan jalan bernama dengan rasio putar balik minimal agar tidak memutar naik lagi
        direct_candidates = [v for v in valid if v["detour_ratio"] <= 1.85]
        pool = direct_candidates if direct_candidates else valid
        best = min(pool, key=lambda x: (not x["has_road_name"], x["duration"]))

        dest_lon_b, dest_lat_b = best["dest_coords"]
        orig_place = await _reverse_place_name(client, snapped_lat, snapped_lon)
        if best["explicit_label"]:
            dest_display = best["explicit_label"]
        else:
            dest_place = await _reverse_place_name(client, dest_lat_b, dest_lon_b)
            dest_display = dest_place or best["dest_label"]
        orig_display = orig_place or origin_name

        return LiveRouteResponse(
            feasible=True,
            origin_label=orig_display,
            destination_label=dest_display,
            destination_coords=best["dest_coords"],
            distance_m=round(best["distance"], 1),
            duration_min=round(best["duration"] / 60.0, 1),
            road_names=best["names"],
            route_geojson={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "origin": orig_display,
                            "destination": dest_display,
                        },
                        "geometry": best["geometry"],
                    }
                ],
            },
        )
