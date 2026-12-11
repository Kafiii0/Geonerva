export interface MagmaStatus {
  source: string;
  volcano_code: string;
  volcano_name: string;
  province: string;
  alert_level: string;
  alert_rank: number;
  latitude: number | null;
  longitude: number | null;
  summary: string;
  visual_other?: string | null;
  climatology_summary?: string | null;
  elevation_m?: number | null;
  reporter_name?: string | null;
  seismic_items: string[];
  recommendations: string[];
  hazard_radius_km: number | null;
  report_period: string;
  report_url: string | null;
  photo_url: string | null;
  published_at: string | null;
  fetched_at: string;
  stale: boolean;
  is_simulation_fallback: boolean;
  disclaimer: string;
  raw_reference_id: string | null;
}

export interface VolcanoDirectoryItem {
  volcano_code: string;
  volcano_name: string;
  province: string;
  alert_level: string;
  alert_rank: number;
  latitude: number | null;
  longitude: number | null;
  report_url: string;
  fetched_at: string;
}

export interface VolcanoDirectoryResponse {
  source: string;
  total_count: number;
  counts_by_level: Record<string, number>;
  fetched_at: string;
  stale: boolean;
  volcanoes: VolcanoDirectoryItem[];
}

export interface ShelterItem {
  shelter_id: string;
  name: string;
  node_id: string;
  district: string;
  capacity: number;
  verified_status: string;
  coordinates: [number, number];
}

export interface RoadEdgeItem {
  edge_id: string;
  name: string;
  from_node: string;
  to_node: string;
  road_class: string;
  length_m: number;
  travel_time_min: number;
  in_hazard_zone: boolean;
}

export interface StudyAreaSummary {
  study_area: string;
  volcano_center: [number, number];
  node_count: number;
  edge_count: number;
  connected_components: number;
  shelter_count: number;
  total_shelter_capacity: number;
  provenance: {
    graph_status: string;
    shelters_status: string;
  };
  shelters: ShelterItem[];
  edges: RoadEdgeItem[];
  graph_geojson: GeoJSON.FeatureCollection;
  shelters_geojson: GeoJSON.FeatureCollection;
}

export type MobilityProfile = "umum" | "lansia_disabilitas" | "kendaraan_evakuasi";

export interface RouteComparison {
  dijkstra_distance_m: number;
  dijkstra_travel_time_min: number;
  dijkstra_edge_ids: string[];
}

export interface RouteResponse {
  feasible: boolean;
  reason: string | null;
  origin_node: string;
  destination_node: string;
  mobility_profile: MobilityProfile;
  excluded_edge_ids: string[];
  node_path: string[];
  edge_ids: string[];
  total_distance_m: number;
  total_travel_time_min: number;
  total_weighted_cost: number;
  baseline_comparison: RouteComparison | null;
  is_simulation_scenario: boolean;
  scenario_label: string;
}

export interface ShelterReachability {
  shelter_id: string;
  name: string;
  node_id: string;
  capacity: number;
  reachable_nodes_before: number;
  reachable_nodes_after: number;
  newly_unreachable_nodes: string[];
}

export interface IsolationAnalysisResponse {
  scenario_id: string;
  scenario_name: string;
  blocked_edge_ids: string[];
  total_nodes: number;
  components_before: number;
  components_after: number;
  component_groups_after: string[][];
  isolated_nodes: string[];
  shelter_reachability: ShelterReachability[];
  is_simulation_scenario: boolean;
  scenario_label: string;
  note: string;
}

export interface FactorContribution {
  factor: string;
  weight: number;
  normalized_value: number | null;
  contribution: number | null;
  is_missing: boolean;
}

export interface ZoneVulnerability {
  zone_id: string;
  zone_name: string;
  node_id: string;
  vulnerability_index: number;
  priority_tier: string;
  data_completeness: number;
  missing_factors: string[];
  factors: FactorContribution[];
}

export interface BpbdContact {
  agency: string;
  phone: string;
  emergency_number: string;
}

export interface RiskSummaryResponse {
  study_area: string;
  formula: string;
  weights: Record<string, number>;
  data_status: string;
  is_official_hazard_status: boolean;
  bpbd_contact?: BpbdContact | null;
  note: string;
  zones: ZoneVulnerability[];
}

export interface LiveRouteResponse {
  feasible: boolean;
  reason: string | null;
  origin_label: string;
  destination_label: string;
  destination_coords: [number, number] | null;
  distance_m: number;
  duration_min: number;
  road_names: string[];
  route_geojson: GeoJSON.FeatureCollection | null;
}

export interface ShelterRecommendResponse {
  volcano_code: string;
  volcano_name: string;
  estimated_evacuees: number;
  sites: RecommendedShelterSite[];
  note: string;
}

export interface RecommendedShelterSite {
  site_id: string;
  place_name: string;
  road_name: string;
  latitude: number;
  longitude: number;
  distance_from_summit_km: number;
  travel_time_from_slope_min: number | null;
  wind_safe: boolean;
  suggested_capacity: number;
  reasons: string[];
}

export interface ShelterAllocationFlow {
  origin_node: string;
  shelter_id: string;
  shelter_name: string;
  assigned_evacuees: number;
  travel_time_min: number;
}

export interface ShelterCapacityStatus {
  shelter_id: string;
  name: string;
  node_id: string;
  capacity: number;
  allocated: number;
  remaining_capacity: number;
}

export interface UnmetZoneDemand {
  node_id: string;
  requested_evacuees: number;
  unmet_evacuees: number;
  reason: string;
}

export interface ShelterAllocateResponse {
  total_requested_evacuees: number;
  total_allocated_evacuees: number;
  total_unmet_evacuees: number;
  allocations: ShelterAllocationFlow[];
  shelter_statuses: ShelterCapacityStatus[];
  unmet_zones: UnmetZoneDemand[];
  is_simulation_scenario: boolean;
  scenario_label: string;
}

export interface EarthquakeItem {
  occurred_at: string;
  magnitude: number;
  depth_km: string;
  region: string;
  potential: string;
  felt_mmi: string | null;
  coordinates: [number, number] | null;
  distance_to_merapi_km: number | null;
  shakemap_url: string | null;
}

export interface BmkgEarthquakeResponse {
  source: string;
  fetched_at: string;
  stale: boolean;
  is_fallback: boolean;
  latest_quake: EarthquakeItem | null;
  felt_quakes: EarthquakeItem[];
}

export interface MerapiWeatherResponse {
  source: string;
  fetched_at: string;
  stale: boolean;
  is_fallback: boolean;
  latitude: number;
  longitude: number;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  wind_direction_cardinal: string | null;
  precipitation_mm: number | null;
  temperature_c: number | null;
  note: string;
}

export interface FirmsHotspotItem {
  latitude: number;
  longitude: number;
  bright_ti4_k: number;
  frp_mw: number;
  acq_date: string;
  acq_time: string;
  confidence: string;
  distance_km: number | null;
}

export interface NasaFirmsResponse {
  source: string;
  fetched_at: string;
  stale: boolean;
  configured: boolean;
  total_indonesia_count: number;
  nearby_count: number;
  max_frp_nearby_mw: number | null;
  hotspots: FirmsHotspotItem[];
}

export interface MagmaFeedResponse {
  fetched_at: string;
  stale: boolean;
  ven: {
    volcano_code: string;
    volcano_name: string;
    alert_level: string;
    datetime_local: string;
    photo_url: string | null;
  } | null;
  vona: {
    volcano_name: string;
    color_code: string;
    issued_utc: string;
    summary: string;
  } | null;
  ground_movement: {
    title: string;
    datetime_local: string;
  } | null;
  earthquake: {
    title: string;
    summary: string;
  } | null;
  press_releases: Array<{
    title: string;
    letter_number: string;
    date: string;
    volcano_name: string | null;
  }>;
}

export interface LocationAwarenessResponse {
  latitude: number;
  longitude: number;
  province: string;
  city: string;
  volcano_zone_name: string | null;
  volcano_zone_remark: string | null;
  ground_movement_level: string | null;
  ground_movement_desc: string | null;
}
