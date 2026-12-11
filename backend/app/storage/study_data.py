import json
from pathlib import Path
from typing import Any

import networkx as nx


class StudyAreaStore:
    """Memuat graf jalan dan lokasi pengungsian kawasan studi dari GeoJSON."""

    def __init__(self, graph_path: Path, shelters_path: Path) -> None:
        self.graph_path = graph_path
        self.shelters_path = shelters_path
        self.graph_geojson: dict[str, Any] = {}
        self.shelters_geojson: dict[str, Any] = {}
        self.graph: nx.Graph = nx.Graph()
        self.reload()

    def reload(self) -> None:
        with self.graph_path.open("r", encoding="utf-8") as fh:
            self.graph_geojson = json.load(fh)
        with self.shelters_path.open("r", encoding="utf-8") as fh:
            self.shelters_geojson = json.load(fh)

        graph = nx.Graph()
        for feature in self.graph_geojson.get("features", []):
            props = feature.get("properties", {})
            coords = feature.get("geometry", {}).get("coordinates", [])
            from_node = props["from_node"]
            to_node = props["to_node"]
            if coords:
                graph.add_node(from_node, lon=coords[0][0], lat=coords[0][1])
                graph.add_node(to_node, lon=coords[-1][0], lat=coords[-1][1])
            graph.add_edge(from_node, to_node, **props)
        self.graph = graph

    def get_summary(self) -> dict[str, Any]:
        shelters = [
            {
                **feature.get("properties", {}),
                "coordinates": feature.get("geometry", {}).get("coordinates", []),
            }
            for feature in self.shelters_geojson.get("features", [])
        ]
        edges = [
            feature.get("properties", {})
            for feature in self.graph_geojson.get("features", [])
        ]
        return {
            "study_area": self.graph_geojson.get("metadata", {}).get("study_area", "Merapi"),
            "volcano_center": [110.4457, -7.5407],
            "node_count": self.graph.number_of_nodes(),
            "edge_count": self.graph.number_of_edges(),
            "connected_components": nx.number_connected_components(self.graph),
            "shelter_count": len(shelters),
            "total_shelter_capacity": sum(int(s.get("capacity", 0)) for s in shelters),
            "provenance": {
                "graph_status": self.graph_geojson.get("metadata", {}).get("data_status"),
                "shelters_status": self.shelters_geojson.get("metadata", {}).get("data_status"),
            },
            "shelters": shelters,
            "edges": edges,
            "graph_geojson": self.graph_geojson,
            "shelters_geojson": self.shelters_geojson,
        }
