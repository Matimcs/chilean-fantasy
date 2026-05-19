from fastapi import APIRouter

from .routes.public_data import router as public_data_router
from .routes.purchases import router as purchases_router
from .routes.leagues import router as leagues_router
from .routes.config import router as config_router
from .routes.admin_sync import router as admin_sync_router
from .routes.admin_ingest import router as admin_ingest_router
from .routes.admin_ingest_squads import router as admin_ingest_squads_router
from .routes.admin_ingest_rankings import router as admin_ingest_rankings_router

router = APIRouter()

router.include_router(public_data_router, tags=["datos"])
router.include_router(leagues_router, tags=["ligas"])
router.include_router(purchases_router, tags=["monetizacion"])
router.include_router(config_router, tags=["config"])
router.include_router(admin_sync_router, tags=["admin"])
router.include_router(admin_ingest_router, tags=["admin"])
router.include_router(admin_ingest_squads_router, tags=["admin"])
router.include_router(admin_ingest_rankings_router, tags=["admin"])

