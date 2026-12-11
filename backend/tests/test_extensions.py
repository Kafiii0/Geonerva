from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.external_hazards import ExternalHazardService


def _test_settings(tmp_path: Path) -> Settings:
    backend_root = Path(__file__).resolve().parent.parent
    return Settings(
        database_path=str(tmp_path / "test_ext.db"),
        study_graph_path=str(backend_root / "data" / "merapi_graph.geojson"),
        shelters_path=str(backend_root / "data" / "merapi_shelters.geojson"),
        vulnerability_path=str(backend_root / "data" / "merapi_vulnerability.json"),
        osrm_enabled=False,
        magma_public_web_enabled=False,
    )


def test_nerva_shelter_respects_capacity_and_reports_unmet(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    with TestClient(app) as client:
        # Skenario memutus N-KINAHREJO dari seluruh pengungsian + permintaan berlebih di N-PAKEM
        res = client.post(
            "/api/shelters/allocate",
            json={
                "demands": [
                    {"node_id": "N-KINAHREJO", "evacuees": 200},
                    {"node_id": "N-PAKEM", "evacuees": 3000},
                ],
                "blocked_edge_ids": ["E-KALIURANG-1", "E-KEPUHARJO-1"],
                "exclude_hazard_zone": False,
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total_requested_evacuees"] == 3200
        assert data["total_unmet_evacuees"] > 200
        assert all(
            s["allocated"] <= s["capacity"] for s in data["shelter_statuses"]
        )
        kinahrejo_unmet = next(
            u for u in data["unmet_zones"] if u["node_id"] == "N-KINAHREJO"
        )
        assert kinahrejo_unmet["unmet_evacuees"] == 200
        assert "terputus" in kinahrejo_unmet["reason"].lower()


@pytest.mark.asyncio
async def test_external_bmkg_and_weather_parsing_and_cache() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "autogempa.json" in url:
            return httpx.Response(
                200,
                json={
                    "Infogempa": {
                        "gempa": {
                            "Tanggal": "10 Des 2026",
                            "Jam": "20:00:00 WIB",
                            "Coordinates": "-7.80,110.40",
                            "Magnitude": "4.8",
                            "Kedalaman": "12 km",
                            "Wilayah": "25 km Tenggara Yogyakarta",
                            "Potensi": "Tidak berpotensi tsunami",
                            "Dirasakan": "III Sleman",
                            "Shakemap": "20261210.mmi.jpg",
                        }
                    }
                },
            )
        if "gempadirasakan.json" in url:
            return httpx.Response(200, json={"Infogempa": {"gempa": []}})
        if "open-meteo.com" in url:
            return httpx.Response(
                200,
                json={
                    "current": {
                        "temperature_2m": 21.4,
                        "precipitation": 1.2,
                        "wind_speed_10m": 18.5,
                        "wind_direction_10m": 135,
                    }
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = ExternalHazardService(http_client=client)
        bmkg = await service.get_bmkg_earthquakes()
        assert bmkg.is_fallback is False
        assert bmkg.latest_quake is not None
        assert bmkg.latest_quake.magnitude == 4.8
        assert bmkg.latest_quake.distance_to_merapi_km is not None

        weather = await service.get_merapi_weather()
        assert weather.is_fallback is False
        assert weather.wind_direction_cardinal == "Tenggara"
        assert weather.wind_speed_kmh == 18.5
