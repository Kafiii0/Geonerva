from __future__ import annotations

import asyncio
import json
import math
from datetime import datetime, timezone
from typing import Any

import httpx
import networkx as nx

from app.storage.database import Database
from app.storage.study_data import StudyAreaStore

OSRM_BASE_URL = "https://router.project-osrm.org"


def _offset_lat_lon(lat: float, lon: float, km: float, bearing_deg: float) -> tuple[float, float]:
    rad = math.radians(bearing_deg)
    d_lat = (km * math.cos(rad)) / 111.32
    d_lon = (km * math.sin(rad)) / (111.32 * max(0.2, math.cos(math.radians(lat))))
    return round(lat + d_lat, 5), round(lon + d_lon, 5)


class VolcanoNetworkStore:
    """Menyediakan graf jalan berbasis jalan nyata OSM (OSRM) untuk setiap gunung api."""

    def __init__(
        self,
        db: Database,
        default_store: StudyAreaStore,
        osrm_enabled: bool = True,
    ) -> None:
        self.db = db
        self.default_store = default_store
        self.osrm_enabled = osrm_enabled
        self._memory_cache: dict[str, StudyAreaStore] = {}
        self._lock = asyncio.Lock()

    def _build_store_from_geojson(
        self,
        graph_geojson: dict[str, Any],
        shelters_geojson: dict[str, Any],
        center: list[float],
    ) -> StudyAreaStore:
        store = StudyAreaStore.__new__(StudyAreaStore)
        store.graph_path = self.default_store.graph_path
        store.shelters_path = self.default_store.shelters_path
        store.graph_geojson = graph_geojson
        store.shelters_geojson = shelters_geojson
        store.volcano_center = center  # type: ignore[attr-defined]

        graph = nx.Graph()
        for feature in graph_geojson.get("features", []):
            props = feature.get("properties", {})
            coords = feature.get("geometry", {}).get("coordinates", [])
            from_node = props["from_node"]
            to_node = props["to_node"]
            if coords:
                graph.add_node(from_node, lon=coords[0][0], lat=coords[0][1])
                graph.add_node(to_node, lon=coords[-1][0], lat=coords[-1][1])
            graph.add_edge(from_node, to_node, **props)
        store.graph = graph
        return store

    def _load_db_network(self, volcano_code: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT graph_geojson, shelters_geojson FROM volcano_networks WHERE volcano_code = ?",
                (volcano_code.upper(),),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["graph_geojson"]), json.loads(row["shelters_geojson"])

    def _save_db_network(
        self,
        volcano_code: str,
        graph_geojson: dict[str, Any],
        shelters_geojson: dict[str, Any],
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO volcano_networks (volcano_code, graph_geojson, shelters_geojson, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(volcano_code) DO UPDATE SET
                    graph_geojson = excluded.graph_geojson,
                    shelters_geojson = excluded.shelters_geojson,
                    created_at = excluded.created_at
                """,
                (
                    volcano_code.upper(),
                    json.dumps(graph_geojson),
                    json.dumps(shelters_geojson),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    async def get_store(
        self,
        volcano_code: str,
        volcano_name: str = "Merapi",
        lat: float | None = None,
        lon: float | None = None,
        hazard_radius_km: float | None = None,
    ) -> StudyAreaStore:
        code = volcano_code.upper()
        if code in self._memory_cache:
            return self._memory_cache[code]

        async with self._lock:
            if code in self._memory_cache:
                return self._memory_cache[code]

            cached = self._load_db_network(code)
            if cached is not None:
                center = [lon or 110.4457, lat or -7.5407]
                store = self._build_store_from_geojson(cached[0], cached[1], center)
                self._memory_cache[code] = store
                return store

            if not self.osrm_enabled or lat is None or lon is None:
                return self.default_store

            try:
                graph_geo, shelters_geo = await self._build_osrm_network(
                    volcano_code=code,
                    volcano_name=volcano_name,
                    lat=lat,
                    lon=lon,
                    hazard_radius_km=hazard_radius_km or 5.0,
                )
                if graph_geo["features"]:
                    self._save_db_network(code, graph_geo, shelters_geo)
                    store = self._build_store_from_geojson(graph_geo, shelters_geo, [lon, lat])
                    self._memory_cache[code] = store
                    return store
            except Exception:
                pass

            return self.default_store

    async def _build_osrm_network(
        self,
        volcano_code: str,
        volcano_name: str,
        lat: float,
        lon: float,
        hazard_radius_km: float,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        inner_km = max(3.5, hazard_radius_km * 0.9)
        outer_km = max(12.0, hazard_radius_km * 2.4)

        bearings = [
            ("UTARA", 0),
            ("TIMUR", 90),
            ("SELATAN", 180),
            ("BARAT", 270),
        ]

        async with httpx.AsyncClient(timeout=10.0) as client:
            async def snap_point(node_id: str, label: str, km: float, deg: float, is_shelter: bool):
                t_lat, t_lon = _offset_lat_lon(lat, lon, km, deg)
                try:
                    res = await client.get(
                        f"{OSRM_BASE_URL}/nearest/v1/driving/{t_lon},{t_lat}",
                        params={"number": 1},
                    )
                    res.raise_for_status()
                    wp = res.json()["waypoints"][0]
                    s_lon, s_lat = wp["location"]
                    road_name = wp.get("name") or label
                    return {
                        "node_id": node_id,
                        "label": f"{label} ({road_name})" if road_name != label else label,
                        "lon": s_lon,
                        "lat": s_lat,
                        "is_shelter": is_shelter,
                    }
                except Exception:
                    return None

            snap_tasks = []
            for dir_name, deg in bearings:
                snap_tasks.append(snap_point(f"Z-{dir_name}", f"Zona {dir_name}", inner_km, deg, False))
                snap_tasks.append(snap_point(f"POSKO-{dir_name}", f"Posko {dir_name}", outer_km, deg, True))

            snapped_raw = await asyncio.gather(*snap_tasks)
            snapped = {item["node_id"]: item for item in snapped_raw if item is not None}

            pairs: list[tuple[str, str, bool]] = []
            for dir_name, _ in bearings:
                z_id = f"Z-{dir_name}"
                p_id = f"POSKO-{dir_name}"
                if z_id in snapped and p_id in snapped:
                    pairs.append((z_id, p_id, True))

            # Hubungkan antar posko agar tersedia rute alternatif
            posko_ids = [f"POSKO-{d}" for d, _ in bearings if f"POSKO-{d}" in snapped]
            for i in range(len(posko_ids)):
                u = posko_ids[i]
                v = posko_ids[(i + 1) % len(posko_ids)]
                if u != v:
                    pairs.append((u, v, False))

            # Hubungkan juga zona dalam ke posko tetangga
            for i, (d, _) in enumerate(bearings):
                z_id = f"Z-{d}"
                next_d = bearings[(i + 1) % len(bearings)][0]
                p_next = f"POSKO-{next_d}"
                if z_id in snapped and p_next in snapped:
                    pairs.append((z_id, p_next, True))

            sem = asyncio.Semaphore(6)

            async def fetch_route_edge(idx: int, u_id: str, v_id: str, in_hazard: bool):
                async with sem:
                    u = snapped[u_id]
                    v = snapped[v_id]
                    try:
                        res = await client.get(
                            f"{OSRM_BASE_URL}/route/v1/driving/{u['lon']},{u['lat']};{v['lon']},{v['lat']}",
                            params={"overview": "full", "geometries": "geojson"},
                        )
                        res.raise_for_status()
                        routes = res.json().get("routes", [])
                        if not routes:
                            return None
                        rt = routes[0]
                        summary_name = rt.get("legs", [{}])[0].get("summary") or f"Koridor {u_id} - {v_id}"
                        return {
                            "type": "Feature",
                            "properties": {
                                "edge_id": f"E-{volcano_code}-{idx + 1}",
                                "name": summary_name,
                                "from_node": u_id,
                                "to_node": v_id,
                                "road_class": "osrm_driving",
                                "length_m": round(float(rt["distance"]), 1),
                                "travel_time_min": round(float(rt["duration"]) / 60.0, 2),
                                "risk_score": 0.72 if in_hazard else 0.25,
                                "accessibility_barrier": 0.30 if in_hazard else 0.15,
                                "density_score": 0.40,
                                "in_hazard_zone": in_hazard,
                            },
                            "geometry": rt["geometry"],
                        }
                    except Exception:
                        return None

            edge_results = await asyncio.gather(
                *(fetch_route_edge(i, u, v, hz) for i, (u, v, hz) in enumerate(pairs))
            )
            features = [f for f in edge_results if f is not None]

        shelter_features = []
        for idx, p_id in enumerate(posko_ids):
            p = snapped[p_id]
            shelter_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "shelter_id": f"SH-{volcano_code}-{idx + 1}",
                        "name": p["label"],
                        "node_id": p_id,
                        "district": volcano_name,
                        "capacity": 450,
                        "verified_status": "Titik aman jalan OSM",
                    },
                    "geometry": {
                        "type": "Point",
                        "coordinates": [p["lon"], p["lat"]],
                    },
                }
            )

        graph_geojson = {
            "type": "FeatureCollection",
            "name": f"{volcano_code.lower()}_osrm_network",
            "metadata": {
                "study_area": volcano_name,
                "data_status": f"Jaringan jalan OSM (OSRM) sekitar {volcano_name}",
                "version": "1.0.0",
                "crs": "EPSG:4326",
            },
            "features": features,
        }
        shelters_geojson = {
            "type": "FeatureCollection",
            "name": f"{volcano_code.lower()}_shelters",
            "metadata": {
                "study_area": volcano_name,
                "data_status": f"Titik evakuasi sekitar {volcano_name}",
            },
            "features": shelter_features,
        }
        return graph_geojson, shelters_geojson
