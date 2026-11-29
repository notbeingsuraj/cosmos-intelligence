"""Database session management for COSMOS INTELLIGENCE."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from cosmos.config import settings
from cosmos.db.models import Base
from cosmos.logging import get_logger

logger = get_logger(__name__)

# Global engine and session factory
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_async_engine() -> AsyncEngine:
    """Get or create the async database engine."""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.database.url,
            pool_size=settings.database.pool_size,
            max_overflow=settings.database.max_overflow,
            pool_pre_ping=settings.database.pool_pre_ping,
            echo=settings.environment == "development",
        )
        logger.info("database_engine_created", pool_size=settings.database.pool_size)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get or create the async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_async_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database sessions."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Initialize database: create schemas, extensions, and tables."""
    engine = get_async_engine()
    
    # Create schemas and extensions
    async with engine.begin() as conn:
        # Create schemas
        for schema in ["ingestion", "literature", "anomaly", "hypothesis"]:
            await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
            logger.info("schema_created", schema=schema)
        
        # Create pgvector extension
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        logger.info("pgvector_extension_created")
    
    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("all_tables_created")
    
    logger.info("database_initialized")


async def close_db() -> None:
    """Close database connections gracefully."""
    global _engine, _session_factory
    if _engine:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        logger.info("database_closed")


@asynccontextmanager
async def db_transaction() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for explicit transaction handling."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# For synchronous operations (Alembic, CLI)
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

_sync_engine = None
_sync_session_factory = None


def get_sync_engine():
    """Get synchronous engine for Alembic migrations."""
    global _sync_engine
    if _sync_engine is None:
        # Convert async URL to sync
        sync_url = settings.database.url.replace("postgresql+asyncpg://", "postgresql://")
        _sync_engine = create_engine(sync_url, poolclass=NullPool)
    return _sync_engine


def get_sync_session_factory():
    """Get synchronous session factory."""
    global _sync_session_factory
    if _sync_session_factory is None:
        _sync_session_factory = sessionmaker(bind=get_sync_engine())
    return _sync_session_factory