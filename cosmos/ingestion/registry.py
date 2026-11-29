"""Adapter registry for ingestion sources."""

from typing import Type, Dict, Optional
from cosmos.ingestion.protocol import SourceAdapter
from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.db.models import Source
from cosmos.db.session import get_db
from cosmos.logging import get_logger
import importlib

logger = get_logger(__name__)

_ADAPTER_REGISTRY: Dict[str, Type] = {}

def register_adapter(source_id: str):
    """Decorator to register an adapter class for a source."""
    def decorator(cls: Type):
        _ADAPTER_REGISTRY[source_id] = cls
        logger.info("adapter_registered", source_id=source_id, adapter_class=cls.__name__)
        return cls
    return decorator

def get_adapter_class(source_id: str) -> Optional[type]:
    """Get adapter class by source_id."""
    return _ADAPTER_REGISTRY.get(source_id)

async def create_adapter(source_id: str, config: dict):
    """Create adapter instance from registry or database."""
    # Try registry first
    adapter_class = get_adapter_class(source_id)
    if adapter_class:
        return adapter_class(source_id, config)
    
    # Fallback: load from database
    async for db in get_db():
        from sqlalchemy import select
        result = await db.execute(select(Source).where(Source.id == source_id))
        source = result.scalar_one_or_none()
        if source and source.adapter_class:
            module_path, class_name = source.adapter_class.rsplit(".", 1)
            module = importlib.import_module(module_path)
            adapter_class = getattr(module, class_name)
            return adapter_class(source_id, config)
    
    raise ValueError(f"No adapter found for source: {source_id}")

def list_registered_adapters() -> list[str]:
    return list(_ADAPTER_REGISTRY.keys())