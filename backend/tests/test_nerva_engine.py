from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _test_settings(tmp_path: Path) -> Settings:
    backend_root = Path(__file__).resolve().parent.parent
    return Settings(
        database_path=str(tmp_path / "test_nerva.db"),
        study_graph_path=str(backend_root / "data" / "merapi_graph.geojson"),
        shelters_path=str(backend_root / "data" / "merapi_shelters.geojson"),
        vulnerability_path=str(backend_root / "data" / "merapi_vulnerability.json"),
        osrm_enabled=False,
        magma_public_web_enabled=False,
    )


def test_nerva_route_hard_constraint_and_baseline_comparison(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    with TestClient(app) as client:
        # Ketika exclude_hazard_zone=True, semua ruas keluar dari N-KINAHREJO terlarang -> tidak ada rute layak.
        blocked_res = client.post(
            "/api/route",
            json={
                "origin_node": "N-KINAHREJO",
                "destination_node": "N-PAKEM",
                "mobility_profile": "umum",
                "exclude_hazard_zone": True,
            },
        )
        assert blocked_res.status_code == 200
        blocked_data = blocked_res.json()
        assert blocked_data["feasible"] is False
        assert "Tidak ada rute layak" in blocked_data["reason"]

        # Jika E-KALIURANG-1 diblokir secara eksplisit dan zona rawan dibuka untuk uji alternatif,
        # rute tidak boleh memuat E-KALIURANG-1 dan harus membandingkan dengan baseline Dijkstra.
        alt_res = client.post(
            "/api/route",
            json={
                "origin_node": "N-KINAHREJO",
                "destination_node": "N-PAKEM",
                "mobility_profile": "lansia_disabilitas",
                "blocked_edge_ids": ["E-KALIURANG-1"],
                "exclude_hazard_zone": False,
            },
        )
        assert alt_res.status_code == 200
        alt_data = alt_res.json()
        assert alt_data["feasible"] is True
        assert "E-KALIURANG-1" not in alt_data["edge_ids"]
        assert "E-KALIURANG-1" in alt_data["excluded_edge_ids"]
        assert alt_data["baseline_comparison"] is not None
        assert alt_data["baseline_comparison"]["dijkstra_distance_m"] > 0
        assert alt_data["is_simulation_scenario"] is True


def test_nerva_route_invalid_node_returns_422(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    with TestClient(app) as client:
        res = client.post(
            "/api/route",
            json={
                "origin_node": "N-TIDAK-ADA",
                "destination_node": "N-PAKEM",
            },
        )
        assert res.status_code == 422


def test_nerva_shadow_isolation_detection_and_validation(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    with TestClient(app) as client:
        bad = client.post(
            "/api/scenarios",
            json={
                "name": "Skenario tidak valid",
                "blocked_edge_ids": ["E-PALSU-999"],
            },
        )
        assert bad.status_code == 422

        created = client.post(
            "/api/scenarios",
            json={
                "name": "Putus Akses Kinahrejo",
                "blocked_edge_ids": ["E-KALIURANG-1", "E-KEPUHARJO-1"],
            },
        )
        assert created.status_code == 201
        scenario = created.json()
        assert scenario["is_simulation_scenario"] is True

        iso = client.get(f"/api/scenarios/{scenario['scenario_id']}/isolation")
        assert iso.status_code == 200
        iso_data = iso.json()
        assert iso_data["components_before"] == 1
        assert iso_data["components_after"] > 1
        assert "N-KINAHREJO" in iso_data["isolated_nodes"]
        assert iso_data["is_simulation_scenario"] is True

        # Pastikan setidaknya satu shelter mengalami penurunan simpul terjangkau
        assert any(
            s["reachable_nodes_after"] < s["reachable_nodes_before"]
            and "N-KINAHREJO" in s["newly_unreachable_nodes"]
            for s in iso_data["shelter_reachability"]
        )

        missing = client.get("/api/scenarios/SCN-UNKNOWN/isolation")
        assert missing.status_code == 404


def test_nerva_risk_deterministic_weights_and_missing_data(tmp_path: Path) -> None:
    app = create_app(_test_settings(tmp_path))
    with TestClient(app) as client:
        res = client.get("/api/risk/summary")
        assert res.status_code == 200
        data = res.json()

        assert data["is_official_hazard_status"] is False
        assert abs(sum(data["weights"].values()) - 1.0) < 1e-6

        dukun = next(z for z in data["zones"] if z["zone_id"] == "Z-DUKUN")
        assert dukun["missing_factors"] == ["elderly_disability_share"]
        assert dukun["data_completeness"] < 1.0
        expected_sum = round(
            sum(f["contribution"] for f in dukun["factors"] if not f["is_missing"]),
            4,
        )
        assert abs(dukun["vulnerability_index"] - expected_sum) < 1e-3
