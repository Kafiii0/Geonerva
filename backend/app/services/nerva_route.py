from __future__ import annotations

import math
from typing import Iterable

import networkx as nx

from app.models.nerva import MobilityProfile, RouteComparison, RouteResponse
from app.storage.study_data import StudyAreaStore

PROFILE_WEIGHTS: dict[MobilityProfile, tuple[float, float, float, float]] = {
    # (alpha=waktu, beta=risiko, gamma=hambatan_aksesibilitas, delta=kepadatan)
    "umum": (0.45, 0.30, 0.15, 0.10),
    "lansia_disabilitas": (0.25, 0.25, 0.40, 0.10),
    "kendaraan_evakuasi": (0.40, 0.25, 0.15, 0.20),
}


def build_constrained_graph(
    base_graph: nx.Graph,
    blocked_edge_ids: Iterable[str],
    exclude_hazard_zone: bool = True,
) -> tuple[nx.Graph, list[str]]:
    """Menghapus ruas terlarang dan zona rawan dari graf sebagai hard constraint."""
    blocked_set = set(blocked_edge_ids)
    constrained = base_graph.copy()
    removed_edges: list[str] = []

    for u, v, data in list(constrained.edges(data=True)):
        edge_id = str(data.get("edge_id", ""))
        in_hazard = bool(data.get("in_hazard_zone", False))
        if edge_id in blocked_set or (exclude_hazard_zone and in_hazard):
            constrained.remove_edge(u, v)
            if edge_id:
                removed_edges.append(edge_id)

    return constrained, sorted(set(removed_edges))


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class NervaRouteService:
    """Mesin optimasi rute evakuasi berbasis A* berbobot dan baseline Dijkstra."""

    def __init__(self, study_store: StudyAreaStore) -> None:
        self.study_store = study_store

    def _compute_edge_costs(
        self, graph: nx.Graph, profile: MobilityProfile
    ) -> None:
        alpha, beta, gamma, delta = PROFILE_WEIGHTS[profile]
        times = [
            float(data.get("travel_time_min", 1.0))
            for _, _, data in graph.edges(data=True)
        ]
        max_time = max(times) if times else 1.0
        max_time = max(max_time, 1e-6)

        for _, _, data in graph.edges(data=True):
            t_norm = float(data.get("travel_time_min", 1.0)) / max_time
            r_norm = float(data.get("risk_score", 0.0))
            a_norm = float(data.get("accessibility_barrier", 0.0))
            k_norm = float(data.get("density_score", 0.0))
            data["weighted_cost"] = max(
                1e-6,
                alpha * t_norm + beta * r_norm + gamma * a_norm + delta * k_norm,
            )

    def _path_metrics(
        self, graph: nx.Graph, node_path: list[str]
    ) -> tuple[list[str], float, float, float]:
        edge_ids: list[str] = []
        total_dist = 0.0
        total_time = 0.0
        total_cost = 0.0
        for idx in range(len(node_path) - 1):
            data = graph[node_path[idx]][node_path[idx + 1]]
            edge_ids.append(str(data["edge_id"]))
            total_dist += float(data.get("length_m", 0.0))
            total_time += float(data.get("travel_time_min", 0.0))
            total_cost += float(data.get("weighted_cost", 0.0))
        return edge_ids, total_dist, total_time, round(total_cost, 4)

    def find_route(
        self,
        origin_node: str,
        destination_node: str,
        mobility_profile: MobilityProfile = "umum",
        blocked_edge_ids: Iterable[str] = (),
        exclude_hazard_zone: bool = True,
        store: StudyAreaStore | None = None,
    ) -> RouteResponse:
        active_store = store or self.study_store
        base_graph = active_store.graph
        if origin_node not in base_graph:
            raise ValueError(f"Simpul asal tidak ditemukan: {origin_node}")
        if destination_node not in base_graph:
            raise ValueError(f"Simpul tujuan tidak ditemukan: {destination_node}")

        constrained, removed_edges = build_constrained_graph(
            base_graph=base_graph,
            blocked_edge_ids=blocked_edge_ids,
            exclude_hazard_zone=exclude_hazard_zone,
        )
        self._compute_edge_costs(constrained, mobility_profile)

        if origin_node == destination_node:
            return RouteResponse(
                feasible=True,
                origin_node=origin_node,
                destination_node=destination_node,
                mobility_profile=mobility_profile,
                excluded_edge_ids=removed_edges,
                node_path=[origin_node],
                edge_ids=[],
                total_distance_m=0.0,
                total_travel_time_min=0.0,
                total_weighted_cost=0.0,
            )

        max_edge_dist = max(
            (float(d.get("length_m", 1.0)) for _, _, d in constrained.edges(data=True)),
            default=1.0,
        )
        # Skala heuristik tetap admissible terhadap weighted_cost minimum.
        min_cost_per_m = min(
            (
                float(d.get("weighted_cost", 1e-6)) / max(float(d.get("length_m", 1.0)), 1.0)
                for _, _, d in constrained.edges(data=True)
            ),
            default=0.0,
        )

        def heuristic(u: str, v: str) -> float:
            if max_edge_dist <= 0 or min_cost_per_m <= 0:
                return 0.0
            nu, nv = constrained.nodes[u], constrained.nodes[v]
            dist = _haversine_m(nu["lat"], nu["lon"], nv["lat"], nv["lon"])
            return dist * min_cost_per_m * 0.5

        try:
            astar_path = nx.astar_path(
                constrained,
                origin_node,
                destination_node,
                heuristic=heuristic,
                weight="weighted_cost",
            )
            dijkstra_path = nx.dijkstra_path(
                constrained,
                origin_node,
                destination_node,
                weight="length_m",
            )
        except nx.NetworkXNoPath:
            return RouteResponse(
                feasible=False,
                reason=(
                    "Tidak ada rute layak menuju tujuan setelah menghapus ruas terlarang "
                    "atau ruas yang terputus."
                ),
                origin_node=origin_node,
                destination_node=destination_node,
                mobility_profile=mobility_profile,
                excluded_edge_ids=removed_edges,
            )

        edge_ids, dist_m, time_min, cost = self._path_metrics(constrained, astar_path)
        d_edges, d_dist_m, d_time_min, _ = self._path_metrics(constrained, dijkstra_path)

        return RouteResponse(
            feasible=True,
            origin_node=origin_node,
            destination_node=destination_node,
            mobility_profile=mobility_profile,
            excluded_edge_ids=removed_edges,
            node_path=astar_path,
            edge_ids=edge_ids,
            total_distance_m=round(dist_m, 2),
            total_travel_time_min=round(time_min, 2),
            total_weighted_cost=cost,
            baseline_comparison=RouteComparison(
                dijkstra_distance_m=round(d_dist_m, 2),
                dijkstra_travel_time_min=round(d_time_min, 2),
                dijkstra_edge_ids=d_edges,
            ),
        )
