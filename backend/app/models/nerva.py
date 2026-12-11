from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


MobilityProfile = Literal["umum", "lansia_disabilitas", "kendaraan_evakuasi"]


class RouteRequest(BaseModel):
    volcano_code: str | None = None
    origin_node: str = Field(min_length=1, max_length=64)
    destination_node: str = Field(min_length=1, max_length=64)
    mobility_profile: MobilityProfile = "umum"
    scenario_id: str | None = None
    blocked_edge_ids: list[str] = Field(default_factory=list)
    exclude_hazard_zone: bool = True


class RouteComparison(BaseModel):
    dijkstra_distance_m: float
    dijkstra_travel_time_min: float
    dijkstra_edge_ids: list[str]


class RouteResponse(BaseModel):
    feasible: bool
    reason: str | None = None
    origin_node: str
    destination_node: str
    mobility_profile: MobilityProfile
    excluded_edge_ids: list[str]
    node_path: list[str] = Field(default_factory=list)
    edge_ids: list[str] = Field(default_factory=list)
    total_distance_m: float = 0.0
    total_travel_time_min: float = 0.0
    total_weighted_cost: float = 0.0
    baseline_comparison: RouteComparison | None = None
    is_simulation_scenario: bool = True
    scenario_label: str = "SIMULASI RUTE EVAKUASI STUDI"


class ScenarioCreateRequest(BaseModel):
    volcano_code: str | None = None
    name: str = Field(min_length=2, max_length=120)
    blocked_edge_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return value.strip()


class ScenarioRecord(BaseModel):
    scenario_id: str
    name: str
    blocked_edge_ids: list[str]
    created_at: datetime
    is_simulation_scenario: bool = True
    scenario_label: str = "SIMULASI SKENARIO PENUTUPAN JALAN"


class ShelterReachability(BaseModel):
    shelter_id: str
    name: str
    node_id: str
    capacity: int
    reachable_nodes_before: int
    reachable_nodes_after: int
    newly_unreachable_nodes: list[str] = Field(default_factory=list)


class IsolationAnalysisResponse(BaseModel):
    scenario_id: str
    scenario_name: str
    blocked_edge_ids: list[str]
    total_nodes: int
    components_before: int
    components_after: int
    component_groups_after: list[list[str]]
    isolated_nodes: list[str]
    shelter_reachability: list[ShelterReachability]
    is_simulation_scenario: bool = True
    scenario_label: str = "SIMULASI SKENARIO PENUTUPAN JALAN"
    note: str = "Hasil simulasi keterisolasian jaringan, bukan kondisi penutupan resmi lapangan."
