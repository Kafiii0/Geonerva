from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import networkx as nx

from app.models.nerva import (
    IsolationAnalysisResponse,
    ScenarioRecord,
    ShelterReachability,
)
from app.services.nerva_route import build_constrained_graph
from app.storage.database import Database
from app.storage.study_data import StudyAreaStore


class NervaShadowService:
    """Mesin simulasi penutupan ruas dan analisis keterisolasian jaringan."""

    def __init__(self, db: Database, study_store: StudyAreaStore) -> None:
        self.db = db
        self.study_store = study_store

    def _valid_edge_ids(self, store: StudyAreaStore | None = None) -> set[str]:
        active_store = store or self.study_store
        return {
            str(data["edge_id"])
            for _, _, data in active_store.graph.edges(data=True)
            if data.get("edge_id")
        }

    def create_scenario(
        self,
        name: str,
        blocked_edge_ids: list[str],
        store: StudyAreaStore | None = None,
    ) -> ScenarioRecord:
        known_edges = self._valid_edge_ids(store)
        unique_blocked = sorted(set(blocked_edge_ids))
        unknown = [edge_id for edge_id in unique_blocked if edge_id not in known_edges]
        if unknown:
            raise ValueError(f"Ruas jalan tidak dikenal: {', '.join(unknown)}")

        scenario_id = f"SCN-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc)

        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO scenarios (scenario_id, name, blocked_edge_ids_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    name,
                    json.dumps(unique_blocked),
                    created_at.isoformat(),
                ),
            )

        return ScenarioRecord(
            scenario_id=scenario_id,
            name=name,
            blocked_edge_ids=unique_blocked,
            created_at=created_at,
        )

    def get_scenario(self, scenario_id: str) -> ScenarioRecord | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT scenario_id, name, blocked_edge_ids_json, created_at
                FROM scenarios
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            ).fetchone()
        if row is None:
            return None
        return ScenarioRecord(
            scenario_id=row["scenario_id"],
            name=row["name"],
            blocked_edge_ids=json.loads(row["blocked_edge_ids_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_scenarios(self) -> list[ScenarioRecord]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT scenario_id, name, blocked_edge_ids_json, created_at
                FROM scenarios
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [
            ScenarioRecord(
                scenario_id=row["scenario_id"],
                name=row["name"],
                blocked_edge_ids=json.loads(row["blocked_edge_ids_json"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def analyze_isolation(
        self, scenario_id: str, store: StudyAreaStore | None = None
    ) -> IsolationAnalysisResponse:
        scenario = self.get_scenario(scenario_id)
        if scenario is None:
            raise KeyError(f"Skenario tidak ditemukan: {scenario_id}")

        active_store = store or self.study_store
        base_graph = active_store.graph
        constrained, removed_edges = build_constrained_graph(
            base_graph=base_graph,
            blocked_edge_ids=scenario.blocked_edge_ids,
            exclude_hazard_zone=False,
        )

        components_before = nx.number_connected_components(base_graph)
        components_after_list = [
            sorted(comp) for comp in nx.connected_components(constrained)
        ]
        components_after_list.sort(key=len, reverse=True)

        shelters = active_store.get_summary()["shelters"]
        shelter_nodes = {str(s["node_id"]) for s in shelters}

        # Simpul terisolasi adalah simpul yang tidak lagi terhubung ke simpul pengungsian mana pun.
        nodes_reaching_shelter_after: set[str] = set()
        for comp in components_after_list:
            comp_set = set(comp)
            if comp_set & shelter_nodes:
                nodes_reaching_shelter_after.update(comp_set)

        isolated_nodes = sorted(set(base_graph.nodes()) - nodes_reaching_shelter_after)

        reachability_list: list[ShelterReachability] = []
        for shelter in shelters:
            s_node = str(shelter["node_id"])
            before_set = (
                nx.node_connected_component(base_graph, s_node)
                if s_node in base_graph
                else set()
            )
            after_set = (
                nx.node_connected_component(constrained, s_node)
                if s_node in constrained
                else set()
            )
            newly_unreachable = sorted(before_set - after_set)
            reachability_list.append(
                ShelterReachability(
                    shelter_id=str(shelter["shelter_id"]),
                    name=str(shelter["name"]),
                    node_id=s_node,
                    capacity=int(shelter["capacity"]),
                    reachable_nodes_before=len(before_set),
                    reachable_nodes_after=len(after_set),
                    newly_unreachable_nodes=newly_unreachable,
                )
            )

        return IsolationAnalysisResponse(
            scenario_id=scenario.scenario_id,
            scenario_name=scenario.name,
            blocked_edge_ids=removed_edges,
            total_nodes=base_graph.number_of_nodes(),
            components_before=components_before,
            components_after=len(components_after_list),
            component_groups_after=components_after_list,
            isolated_nodes=isolated_nodes,
            shelter_reachability=reachability_list,
        )
