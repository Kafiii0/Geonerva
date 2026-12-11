from __future__ import annotations

import networkx as nx
from pydantic import BaseModel, Field

from app.services.nerva_route import build_constrained_graph
from app.storage.study_data import StudyAreaStore


class ZoneDemandInput(BaseModel):
    node_id: str = Field(min_length=1, max_length=64)
    evacuees: int = Field(ge=0, le=100000)


class ShelterAllocateRequest(BaseModel):
    volcano_code: str | None = None
    demands: list[ZoneDemandInput] = Field(default_factory=list)
    blocked_edge_ids: list[str] = Field(default_factory=list)
    exclude_hazard_zone: bool = False


class ShelterAllocationFlow(BaseModel):
    origin_node: str
    shelter_id: str
    shelter_name: str
    assigned_evacuees: int
    travel_time_min: float


class ShelterCapacityStatus(BaseModel):
    shelter_id: str
    name: str
    node_id: str
    capacity: int
    allocated: int
    remaining_capacity: int


class UnmetZoneDemand(BaseModel):
    node_id: str
    requested_evacuees: int
    unmet_evacuees: int
    reason: str


class ShelterAllocateResponse(BaseModel):
    total_requested_evacuees: int
    total_allocated_evacuees: int
    total_unmet_evacuees: int
    allocations: list[ShelterAllocationFlow]
    shelter_statuses: list[ShelterCapacityStatus]
    unmet_zones: list[UnmetZoneDemand]
    is_simulation_scenario: bool = True
    scenario_label: str = "SIMULASI ALOKASI PENGUNGSIAN (MINIMUM COST FLOW)"


DEFAULT_STUDY_DEMANDS: list[ZoneDemandInput] = [
    ZoneDemandInput(node_id="N-KINAHREJO", evacuees=320),
    ZoneDemandInput(node_id="N-GLAGAHARJO", evacuees=280),
    ZoneDemandInput(node_id="N-KEPUHARJO", evacuees=340),
    ZoneDemandInput(node_id="N-KALIURANG", evacuees=410),
    ZoneDemandInput(node_id="N-DUKUN", evacuees=290),
    ZoneDemandInput(node_id="N-SELO", evacuees=260),
]


class NervaShelterService:
    """Alokasi pengungsi berbasis Minimum Cost Flow dengan kendala kapasitas dan graf terputus."""

    def __init__(self, study_store: StudyAreaStore) -> None:
        self.study_store = study_store

    def allocate(
        self,
        demands: list[ZoneDemandInput],
        blocked_edge_ids: list[str],
        exclude_hazard_zone: bool = False,
        store: StudyAreaStore | None = None,
    ) -> ShelterAllocateResponse:
        active_store = store or self.study_store
        base_graph = active_store.graph
        if demands:
            active_demands = demands
        elif all(d.node_id in base_graph for d in DEFAULT_STUDY_DEMANDS):
            active_demands = DEFAULT_STUDY_DEMANDS
        else:
            zone_nodes = sorted(n for n in base_graph.nodes() if str(n).startswith("Z-"))
            if not zone_nodes:
                zone_nodes = sorted(base_graph.nodes())[:4]
            active_demands = [ZoneDemandInput(node_id=str(n), evacuees=300) for n in zone_nodes]

        for item in active_demands:
            if item.node_id not in base_graph:
                raise ValueError(f"Simpul asal permintaan tidak ditemukan: {item.node_id}")

        constrained, _ = build_constrained_graph(
            base_graph=base_graph,
            blocked_edge_ids=blocked_edge_ids,
            exclude_hazard_zone=exclude_hazard_zone,
        )

        shelters = active_store.get_summary()["shelters"]
        total_demand = sum(d.evacuees for d in active_demands)

        flow_net = nx.DiGraph()
        flow_net.add_node("SRC", demand=-total_demand)
        flow_net.add_node("SINK", demand=total_demand)
        flow_net.add_node("UNMET", demand=0)
        flow_net.add_edge("UNMET", "SINK", capacity=total_demand, weight=0)

        shelter_by_id = {str(s["shelter_id"]): s for s in shelters}
        for s in shelters:
            s_id = str(s["shelter_id"])
            cap = int(s["capacity"])
            flow_net.add_node(s_id, demand=0)
            flow_net.add_edge(s_id, "SINK", capacity=cap, weight=0)

        reachable_shelter_map: dict[tuple[str, str], float] = {}
        origin_has_reachable_shelter: dict[str, bool] = {}

        for d in active_demands:
            origin_node_key = f"ORG::{d.node_id}"
            flow_net.add_node(origin_node_key, demand=0)
            flow_net.add_edge("SRC", origin_node_key, capacity=d.evacuees, weight=0)
            flow_net.add_edge(origin_node_key, "UNMET", capacity=d.evacuees, weight=10_000_000)

            has_path = False
            for s in shelters:
                s_id = str(s["shelter_id"])
                s_node = str(s["node_id"])
                try:
                    travel_min = float(
                        nx.dijkstra_path_length(
                            constrained, d.node_id, s_node, weight="travel_time_min"
                        )
                    )
                    has_path = True
                    reachable_shelter_map[(d.node_id, s_id)] = travel_min
                    flow_net.add_edge(
                        origin_node_key,
                        s_id,
                        capacity=d.evacuees,
                        weight=max(1, int(round(travel_min * 100))),
                    )
                except nx.NetworkXNoPath:
                    continue
            origin_has_reachable_shelter[d.node_id] = has_path

        flow_dict = nx.min_cost_flow(flow_net)

        allocations: list[ShelterAllocationFlow] = []
        allocated_per_shelter: dict[str, int] = {s_id: 0 for s_id in shelter_by_id}
        unmet_zones: list[UnmetZoneDemand] = []
        total_allocated = 0
        total_unmet = 0

        for d in active_demands:
            origin_node_key = f"ORG::{d.node_id}"
            origin_flows = flow_dict.get(origin_node_key, {})
            for s_id, s in shelter_by_id.items():
                assigned = int(origin_flows.get(s_id, 0))
                if assigned > 0:
                    allocated_per_shelter[s_id] += assigned
                    total_allocated += assigned
                    allocations.append(
                        ShelterAllocationFlow(
                            origin_node=d.node_id,
                            shelter_id=s_id,
                            shelter_name=str(s["name"]),
                            assigned_evacuees=assigned,
                            travel_time_min=round(
                                reachable_shelter_map[(d.node_id, s_id)], 2
                            ),
                        )
                    )
            unmet = int(origin_flows.get("UNMET", 0))
            if unmet > 0:
                total_unmet += unmet
                reason = (
                    "Jalur menuju seluruh pengungsian terputus pada skenario."
                    if not origin_has_reachable_shelter[d.node_id]
                    else "Kapasitas barak yang masih terjangkau tidak mencukupi."
                )
                unmet_zones.append(
                    UnmetZoneDemand(
                        node_id=d.node_id,
                        requested_evacuees=d.evacuees,
                        unmet_evacuees=unmet,
                        reason=reason,
                    )
                )

        shelter_statuses = [
            ShelterCapacityStatus(
                shelter_id=s_id,
                name=str(s["name"]),
                node_id=str(s["node_id"]),
                capacity=int(s["capacity"]),
                allocated=allocated_per_shelter[s_id],
                remaining_capacity=int(s["capacity"]) - allocated_per_shelter[s_id],
            )
            for s_id, s in shelter_by_id.items()
        ]

        return ShelterAllocateResponse(
            total_requested_evacuees=total_demand,
            total_allocated_evacuees=total_allocated,
            total_unmet_evacuees=total_unmet,
            allocations=allocations,
            shelter_statuses=shelter_statuses,
            unmet_zones=unmet_zones,
        )
