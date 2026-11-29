"""Health check endpoints for COSMOS INTELLIGENCE."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from cosmos.config import settings
from cosmos.db.session import get_db

logger = structlog.get_logger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Comprehensive health check with database, pgvector, and schema verification."""
    try:
        # Check database connectivity
        result = await db.execute(text("SELECT 1"))
        db_healthy = result.scalar() == 1
        
        # Check pgvector extension
        pgvector_result = await db.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        )
        pgvector_healthy = pgvector_result.scalar() == "vector"
        
        # Check schemas exist
        schemas_result = await db.execute(text("""
            SELECT schema_name FROM information_schema.schemata 
            WHERE schema_name IN ('public', 'ingestion', 'literature', 'anomaly', 'hypothesis')
        """))
        schemas = [row[0] for row in schemas_result.fetchall()]
        schemas_healthy = len(schemas) == 5
        
        healthy = db_healthy and pgvector_healthy and schemas_healthy
        
        return {
            "status": "healthy" if healthy else "degraded",
            "version": "0.1.0",
            "environment": settings.environment,
            "checks": {
                "database": "ok" if db_healthy else "failed",
                "pgvector": "ok" if pgvector_healthy else "failed",
                "schemas": "ok" if schemas_healthy else "failed",
                "schemas_found": schemas,
            },
        }
    except Exception as e:
        logger.error("health_check_failed", error=str(e))
        raise HTTPException(status_code=503, detail="Service unhealthy")


@router.get("/health/live")
async def liveness_check():
    """Kubernetes liveness probe - always returns ok if app is running."""
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness_check(db: AsyncSession = Depends(get_db)):
    """Kubernetes readiness probe - checks dependencies."""
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception as e:
        logger.error("readiness_check_failed", error=str(e))
        raise HTTPException(status_code=503, detail="Not ready")