from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.models.magma import MagmaStatusResponse, VolcanoDirectoryResponse
from app.models.nerva import (
    IsolationAnalysisResponse,
    RouteRequest,
    RouteResponse,
    ScenarioCreateRequest,
    ScenarioRecord,
)
from app.services.external_hazards import (
    BmkgEarthquakeResponse,
    ExternalHazardService,
    MerapiWeatherResponse,
    NasaFirmsResponse,
)
from app.services.live_route import (
    LiveRouteRequest,
    LiveRouteResponse,
    compute_live_osrm_route,
)
from app.services.magma_client import MagmaService
from app.services.magma_hub import (
    LocationAwarenessResponse,
    MagmaFeedResponse,
    MagmaHubService,
)
from app.services.nerva_risk import NervaRiskService, RiskSummaryResponse
from app.services.nerva_route import NervaRouteService
from app.services.nerva_shadow import NervaShadowService
from app.services.nerva_shelter import (
    NervaShelterService,
    ShelterAllocateRequest,
    ShelterAllocateResponse,
)
from app.services.shelter_recommender import (
    ShelterRecommendRequest,
    ShelterRecommendResponse,
    recommend_shelter_sites,
)
from app.services.volcano_network import VolcanoNetworkStore
from app.storage.study_data import StudyAreaStore

router = APIRouter(prefix="/api", tags=["geonerva"])


def get_magma_service(request: Request) -> MagmaService:
    return request.app.state.magma_service


def get_magma_hub(request: Request) -> MagmaHubService:
    return request.app.state.magma_hub


def get_study_store(request: Request) -> StudyAreaStore:
    return request.app.state.study_store


def get_route_service(request: Request) -> NervaRouteService:
    return request.app.state.route_service


def get_shadow_service(request: Request) -> NervaShadowService:
    return request.app.state.shadow_service


def get_risk_service(request: Request) -> NervaRiskService:
    return request.app.state.risk_service


def get_shelter_service(request: Request) -> NervaShelterService:
    return request.app.state.shelter_service


def get_external_service(request: Request) -> ExternalHazardService:
    return request.app.state.external_service


def get_volcano_networks(request: Request) -> VolcanoNetworkStore:
    return request.app.state.volcano_networks


async def resolve_volcano_store(
    volcano_code: str | None,
    magma_service: MagmaService,
    volcano_networks: VolcanoNetworkStore,
) -> StudyAreaStore:
    if not volcano_code:
        return volcano_networks.default_store
    code = volcano_code.upper()
    directory = await magma_service.get_all_volcanoes(force_refresh=False)
    match = next((v for v in directory.volcanoes if v.volcano_code == code), None)
    if match is None:
        return await volcano_networks.get_store(code)
    return await volcano_networks.get_store(
        volcano_code=code,
        volcano_name=match.volcano_name,
        lat=match.latitude,
        lon=match.longitude,
        hazard_radius_km=5.0,
    )


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/magma/latest", response_model=MagmaStatusResponse)
async def get_magma_latest(
    force_refresh: bool = Query(default=False),
    volcano_code: str | None = Query(default=None),
    magma_service: MagmaService = Depends(get_magma_service),
) -> MagmaStatusResponse:
    return await magma_service.get_latest(
        force_refresh=force_refresh, volcano_code=volcano_code
    )


@router.get("/magma/volcanoes", response_model=VolcanoDirectoryResponse)
async def get_magma_volcanoes(
    force_refresh: bool = Query(default=False),
    magma_service: MagmaService = Depends(get_magma_service),
) -> VolcanoDirectoryResponse:
    return await magma_service.get_all_volcanoes(force_refresh=force_refresh)


@router.get("/magma/feed", response_model=MagmaFeedResponse)
async def get_magma_feed(
    force_refresh: bool = Query(default=False),
    magma_hub: MagmaHubService = Depends(get_magma_hub),
) -> MagmaFeedResponse:
    return await magma_hub.get_feed(force_refresh=force_refresh)


@router.get("/magma/location-awareness", response_model=LocationAwarenessResponse)
async def get_location_awareness(
    lat: float = Query(ge=-15.0, le=10.0),
    lon: float = Query(ge=90.0, le=145.0),
    magma_hub: MagmaHubService = Depends(get_magma_hub),
) -> LocationAwarenessResponse:
    return await magma_hub.check_location(lat=lat, lon=lon)


@router.get("/magma/wms")
async def proxy_magma_wms(
    bbox: str = Query(...),
    layers: str = Query(default="stakeholder_pvmbg:Jabar_Zonasi"),
    width: int = Query(default=256, ge=64, le=1024),
    height: int = Query(default=256, ge=64, le=1024),
    magma_hub: MagmaHubService = Depends(get_magma_hub),
) -> Response:
    tile = await magma_hub.get_wms_tile(layers=layers, bbox=bbox, width=width, height=height)
    if not tile:
        return Response(status_code=204)
    return Response(
        content=tile,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=1800"},
    )


@router.get("/study-area/summary")
async def get_study_area_summary(
    volcano_code: str | None = Query(default=None),
    magma_service: MagmaService = Depends(get_magma_service),
    volcano_networks: VolcanoNetworkStore = Depends(get_volcano_networks),
) -> dict:
    store = await resolve_volcano_store(volcano_code, magma_service, volcano_networks)
    return store.get_summary()


@router.post("/route/live", response_model=LiveRouteResponse)
async def compute_live_route(
    payload: LiveRouteRequest,
    magma_service: MagmaService = Depends(get_magma_service),
) -> LiveRouteResponse:
    status = await magma_service.get_latest(volcano_code=payload.volcano_code)
    if status.latitude is None or status.longitude is None:
        raise HTTPException(
            status_code=422,
            detail=f"Koordinat gunung api tidak tersedia: {payload.volcano_code}",
        )
    return await compute_live_osrm_route(
        volcano_lat=status.latitude,
        volcano_lon=status.longitude,
        hazard_radius_km=status.hazard_radius_km,
        origin_lat=payload.origin_lat,
        origin_lon=payload.origin_lon,
        dest_lat=payload.dest_lat,
        dest_lon=payload.dest_lon,
        destinations=payload.destinations,
        exclude_destinations=payload.exclude_destinations,
    )


@router.post("/route", response_model=RouteResponse)
async def compute_route(
    payload: RouteRequest,
    route_service: NervaRouteService = Depends(get_route_service),
    shadow_service: NervaShadowService = Depends(get_shadow_service),
    magma_service: MagmaService = Depends(get_magma_service),
    volcano_networks: VolcanoNetworkStore = Depends(get_volcano_networks),
) -> RouteResponse:
    store = await resolve_volcano_store(payload.volcano_code, magma_service, volcano_networks)
    blocked_edges = list(payload.blocked_edge_ids)
    if payload.scenario_id:
        scenario = shadow_service.get_scenario(payload.scenario_id)
        if scenario is None:
            raise HTTPException(
                status_code=404,
                detail=f"Skenario tidak ditemukan: {payload.scenario_id}",
            )
        blocked_edges.extend(scenario.blocked_edge_ids)

    try:
        return route_service.find_route(
            origin_node=payload.origin_node,
            destination_node=payload.destination_node,
            mobility_profile=payload.mobility_profile,
            blocked_edge_ids=blocked_edges,
            exclude_hazard_zone=payload.exclude_hazard_zone,
            store=store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/scenarios", response_model=ScenarioRecord, status_code=201)
async def create_scenario(
    payload: ScenarioCreateRequest,
    shadow_service: NervaShadowService = Depends(get_shadow_service),
    magma_service: MagmaService = Depends(get_magma_service),
    volcano_networks: VolcanoNetworkStore = Depends(get_volcano_networks),
) -> ScenarioRecord:
    store = await resolve_volcano_store(payload.volcano_code, magma_service, volcano_networks)
    try:
        return shadow_service.create_scenario(
            name=payload.name,
            blocked_edge_ids=payload.blocked_edge_ids,
            store=store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/scenarios", response_model=list[ScenarioRecord])
async def list_scenarios(
    shadow_service: NervaShadowService = Depends(get_shadow_service),
) -> list[ScenarioRecord]:
    return shadow_service.list_scenarios()


@router.get("/scenarios/{scenario_id}/isolation", response_model=IsolationAnalysisResponse)
async def get_scenario_isolation(
    scenario_id: str,
    volcano_code: str | None = Query(default=None),
    shadow_service: NervaShadowService = Depends(get_shadow_service),
    magma_service: MagmaService = Depends(get_magma_service),
    volcano_networks: VolcanoNetworkStore = Depends(get_volcano_networks),
) -> IsolationAnalysisResponse:
    store = await resolve_volcano_store(volcano_code, magma_service, volcano_networks)
    try:
        return shadow_service.analyze_isolation(scenario_id, store=store)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/risk/summary", response_model=RiskSummaryResponse)
async def get_risk_summary(
    volcano_code: str | None = Query(default=None),
    risk_service: NervaRiskService = Depends(get_risk_service),
    magma_service: MagmaService = Depends(get_magma_service),
    external_service: ExternalHazardService = Depends(get_external_service),
) -> RiskSummaryResponse:
    if not volcano_code or volcano_code.upper() == "MER":
        return risk_service.get_summary()
    status = await magma_service.get_latest(volcano_code=volcano_code)
    wind_deg: float | None = None
    precip_mm: float | None = None
    if status.latitude is not None and status.longitude is not None:
        try:
            weather = await external_service.get_weather(lat=status.latitude, lon=status.longitude)
            wind_deg = weather.wind_direction_deg
            precip_mm = weather.precipitation_mm
        except Exception:
            pass
    return risk_service.get_summary_for_volcano(
        volcano_code=status.volcano_code,
        volcano_name=status.volcano_name,
        province=status.province,
        alert_rank=status.alert_rank,
        hazard_radius_km=status.hazard_radius_km or 2.0,
        wind_direction_deg=wind_deg,
        precipitation_mm=precip_mm,
    )


@router.post("/shelters/recommend", response_model=ShelterRecommendResponse)
async def recommend_shelters(
    payload: ShelterRecommendRequest,
    magma_service: MagmaService = Depends(get_magma_service),
    external_service: ExternalHazardService = Depends(get_external_service),
) -> ShelterRecommendResponse:
    status = await magma_service.get_latest(volcano_code=payload.volcano_code)
    if status.latitude is None or status.longitude is None:
        raise HTTPException(
            status_code=422,
            detail=f"Koordinat gunung api tidak tersedia: {payload.volcano_code}",
        )
    weather = await external_service.get_merapi_weather(
        lat=status.latitude, lon=status.longitude
    )
    return await recommend_shelter_sites(
        volcano_code=status.volcano_code,
        volcano_name=status.volcano_name,
        volcano_lat=status.latitude,
        volcano_lon=status.longitude,
        hazard_radius_km=status.hazard_radius_km,
        wind_from_deg=weather.wind_direction_deg if not weather.is_fallback else None,
        estimated_evacuees=payload.estimated_evacuees,
    )


@router.post("/shelters/allocate", response_model=ShelterAllocateResponse)
async def allocate_shelters(
    payload: ShelterAllocateRequest,
    shelter_service: NervaShelterService = Depends(get_shelter_service),
    magma_service: MagmaService = Depends(get_magma_service),
    volcano_networks: VolcanoNetworkStore = Depends(get_volcano_networks),
) -> ShelterAllocateResponse:
    store = await resolve_volcano_store(payload.volcano_code, magma_service, volcano_networks)
    try:
        return shelter_service.allocate(
            demands=payload.demands,
            blocked_edge_ids=payload.blocked_edge_ids,
            exclude_hazard_zone=payload.exclude_hazard_zone,
            store=store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/external/bmkg", response_model=BmkgEarthquakeResponse)
async def get_bmkg_earthquakes(
    force_refresh: bool = Query(default=False),
    external_service: ExternalHazardService = Depends(get_external_service),
) -> BmkgEarthquakeResponse:
    return await external_service.get_bmkg_earthquakes(force_refresh=force_refresh)


@router.get("/external/weather", response_model=MerapiWeatherResponse)
async def get_merapi_weather(
    force_refresh: bool = Query(default=False),
    lat: float | None = Query(default=None),
    lon: float | None = Query(default=None),
    external_service: ExternalHazardService = Depends(get_external_service),
) -> MerapiWeatherResponse:
    return await external_service.get_merapi_weather(
        force_refresh=force_refresh, lat=lat, lon=lon
    )


@router.get("/external/firms", response_model=NasaFirmsResponse)
async def get_firms_hotspots(
    force_refresh: bool = Query(default=False),
    lat: float | None = Query(default=None),
    lon: float | None = Query(default=None),
    radius_km: float = Query(default=25.0, ge=1.0, le=200.0),
    external_service: ExternalHazardService = Depends(get_external_service),
) -> NasaFirmsResponse:
    return await external_service.get_firms_hotspots(
        lat=lat, lon=lon, radius_km=radius_km, force_refresh=force_refresh
    )
