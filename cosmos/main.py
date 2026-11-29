"""Main FastAPI application for COSMOS INTELLIGENCE."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
import structlog
import uuid

from cosmos.config import settings
from cosmos.logging import setup_logging, get_logger, bind_correlation_id, clear_correlation_id
from cosmos.db.session import init_db, close_db
from cosmos.api.health import router as health_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    setup_logging(settings.log_level, json_logs=settings.environment == "production")
    logger.info("application_starting", version="0.1.0", environment=settings.environment)
    
    await init_db()
    logger.info("database_initialized")
    
    yield
    
    # Shutdown
    logger.info("application_shutting_down")
    await close_db()


app = FastAPI(
    title="COSMOS INTELLIGENCE API",
    description="Autonomous scientific intelligence platform for space research",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url="/redoc" if settings.environment != "production" else None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.dashboard.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Correlation ID middleware
@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    correlation_id = request.headers.get("X-Correlation-ID", "")
    if not correlation_id:
        correlation_id = str(uuid.uuid4())
    
    bind_correlation_id(correlation_id)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    clear_correlation_id()
    return response


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(
        "request_started",
        method=request.method,
        path=request.url.path,
        query_params=dict(request.query_params),
    )
    
    response = await call_next(request)
    
    logger.info(
        "request_completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
    )
    return response


app.include_router(health_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "name": "COSMOS INTELLIGENCE",
        "version": "0.1.0",
        "description": "Autonomous scientific intelligence platform for space research",
        "docs": "/docs",
        "health": "/api/v1/health",
    }