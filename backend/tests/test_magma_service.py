from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.services.magma_client import MagmaService
from app.storage.database import Database


def _base_settings(tmp_path: Path, **overrides) -> Settings:
    backend_root = Path(__file__).resolve().parent.parent
    defaults = {
        "database_path": str(tmp_path / "test.db"),
        "study_graph_path": str(backend_root / "data" / "merapi_graph.geojson"),
        "shelters_path": str(backend_root / "data" / "merapi_shelters.geojson"),
        "magma_poll_interval_seconds": 3,
        "magma_token_refresh_min_seconds": 3600,
        "magma_cache_ttl_seconds": 60,
        "magma_public_web_enabled": False,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_poll_interval_below_3_seconds_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _base_settings(tmp_path, magma_poll_interval_seconds=2)


def test_token_refresh_below_1_hour_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _base_settings(tmp_path, magma_token_refresh_min_seconds=1800)


@pytest.mark.asyncio
async def test_magma_official_cache_preserved_on_upstream_failure(tmp_path: Path) -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "volcano_code": "MERAPI",
                        "volcano_name": "Merapi",
                        "alert_level": "Level III (Siaga)",
                        "summary": "Aktivitas vulkanik masih tinggi.",
                        "recommendations": ["Tidak beraktivitas di daerah potensi bahaya."],
                        "hazard_radius_km": 5.0,
                        "published_at": "2026-12-10T12:00:00Z",
                    }
                },
            )
        return httpx.Response(503, json={"detail": "upstream unavailable"})

    settings = _base_settings(
        tmp_path,
        magma_api_base_url="https://magma.example.local",
        magma_bearer_token="test-token",
    )
    db = Database(Path(settings.database_path))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = MagmaService(settings=settings, db=db, http_client=client)

        first = await service.get_latest()
        assert first.source == "MAGMA Indonesia, PVMBG"
        assert first.summary == "Aktivitas vulkanik masih tinggi."
        assert first.stale is False
        assert first.is_simulation_fallback is False

        # Simulasi melewati window polling agar request kedua memanggil upstream yang gagal
        service._last_upstream_attempt = None
        second = await service.get_latest(force_refresh=True)
        assert second.summary == "Aktivitas vulkanik masih tinggi."
        assert second.alert_level == "Level III (Siaga)"
        assert second.stale is True
        assert second.is_simulation_fallback is False


@pytest.mark.asyncio
async def test_magma_polling_rate_limit_uses_cache(tmp_path: Path) -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            200,
            json={
                "data": {
                    "volcano_code": "MERAPI",
                    "volcano_name": "Merapi",
                    "alert_level": "Level III (Siaga)",
                    "summary": "Status resmi.",
                    "published_at": "2026-12-10T12:00:00Z",
                }
            },
        )

    settings = _base_settings(
        tmp_path,
        magma_api_base_url="https://magma.example.local",
        magma_bearer_token="test-token",
    )
    db = Database(Path(settings.database_path))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = MagmaService(settings=settings, db=db, http_client=client)
        await service.get_latest(force_refresh=True)
        await service.get_latest(force_refresh=True)
        assert call_count == 1


def test_api_endpoints_magma_and_study_area(tmp_path: Path) -> None:
    settings = _base_settings(tmp_path)
    app = create_app(settings=settings)
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        magma = client.get("/api/magma/latest")
        assert magma.status_code == 200
        body = magma.json()
        assert body["is_simulation_fallback"] is True
        assert body["stale"] is True
        assert "bukan kanal peringatan resmi PVMBG" in body["disclaimer"]

        study = client.get("/api/study-area/summary")
        assert study.status_code == 200
        study_body = study.json()
        assert study_body["study_area"] == "Merapi"
        assert study_body["node_count"] >= 10
        assert study_body["edge_count"] == 14
        assert study_body["shelter_count"] == 5
        assert study_body["connected_components"] == 1
