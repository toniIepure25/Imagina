from fastapi import APIRouter

from app.core.config import settings
from app.core.platform.db_security import encryption_status

router = APIRouter(tags=["health"])


@router.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "database": "sqlite",
        "database_encryption": encryption_status(),
    }
