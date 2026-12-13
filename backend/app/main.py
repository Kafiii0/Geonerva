from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import Settings, get_settings
from app.services.external_hazards import ExternalHazardService
from app.services.magma_client import MagmaService
from app.services.magma_hub import MagmaHubService
from app.services.nerva_risk import NervaRiskService
from app.services.nerva_route import NervaRouteService
from app.services.nerva_shadow import NervaShadowService
from app.services.nerva_shelter import NervaShelterService
from app.services.volcano_network import VolcanoNetworkStore
from app.storage.database import Database
from app.storage.study_data import StudyAreaStore


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(cfg.resolve_path(cfg.database_path))
        study_store = StudyAreaStore(
            graph_path=cfg.resolve_path(cfg.study_graph_path),
            shelters_path=cfg.resolve_path(cfg.shelters_path),
        )
        magma_service = MagmaService(settings=cfg, db=db)
        route_service = NervaRouteService(study_store=study_store)
        shadow_service = NervaShadowService(db=db, study_store=study_store)
        risk_service = NervaRiskService(data_path=cfg.resolve_path(cfg.vulnerability_path))
        shelter_service = NervaShelterService(study_store=study_store)
        external_service = ExternalHazardService(firms_map_key=cfg.nasa_firms_map_key)
        magma_hub = MagmaHubService(settings=cfg, magma_service=magma_service)
        volcano_networks = VolcanoNetworkStore(
            db=db,
            default_store=study_store,
            osrm_enabled=cfg.osrm_enabled,
        )

        app.state.settings = cfg
        app.state.db = db
        app.state.study_store = study_store
        app.state.magma_service = magma_service
        app.state.magma_hub = magma_hub
        app.state.route_service = route_service
        app.state.shadow_service = shadow_service
        app.state.risk_service = risk_service
        app.state.shelter_service = shelter_service
        app.state.external_service = external_service
        app.state.volcano_networks = volcano_networks
        yield

    app = FastAPI(
        title="GEONERVA API",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list or ["*"],
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
