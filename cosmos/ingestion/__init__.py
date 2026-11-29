"""Ingestion module for COSMOS INTELLIGENCE."""

from cosmos.ingestion.protocol import SourceAdapter, SourceMetadata, SourceRecord
from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.registry import register_adapter, create_adapter, get_adapter_class, list_registered_adapters
from cosmos.ingestion.mixins import RetryMixin, RateLimitMixin, CheckpointMixin, RawPreservationMixin
from cosmos.ingestion.checkpoints import IngestionCheckpointManager, IngestionCheckpoint
from cosmos.ingestion.raw_storage import RawStorage
from cosmos.ingestion.rate_limiter import AdaptiveTokenBucket
from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
from cosmos.ingestion.exceptions import (
    IngestionError, RateLimitExceededError, AdapterNotFoundError,
    ValidationError, CheckpointError, RawStorageError,
)
from cosmos.ingestion.pipeline import IngestionPipeline
from cosmos.ingestion.normalization import (
    CoordinateNormalizer, UnitNormalizer, EpochConverter,
    NormalizedCoordinates, NormalizedQuantity,
)
from cosmos.ingestion.deduplication import DeduplicationManager, DeduplicationResult
from cosmos.ingestion.entity_resolution import EntityResolver, EntityMatch
from cosmos.ingestion.validators import ScientificValidator, ValidationResult
from cosmos.ingestion.enrichment import EnrichmentPipeline, EnrichedRecord

# Import adapters to register them
from cosmos.ingestion.adapters import (
    NasaAdsAdapter,
    ArxivAdapter,
    ExoplanetArchiveAdapter,
    MastAdapter,
    JplHorizonsAdapter,
    GaiaArchiveAdapter,
    NoaaSwpcAdapter,
)

__all__ = [
    # Protocol
    "SourceAdapter", "SourceMetadata", "SourceRecord",
    # Base
    "AbstractBaseAdapter",
    # Registry
    "register_adapter", "create_adapter", "get_adapter_class", "list_registered_adapters",
    # Mixins
    "RetryMixin", "RateLimitMixin", "CheckpointMixin", "RawPreservationMixin",
    # Checkpoints
    "IngestionCheckpointManager", "IngestionCheckpoint",
    # Raw storage
    "RawStorage",
    # Rate limiter
    "AdaptiveTokenBucket",
    # Provenance
    "ProvenanceTracker", "ProvenanceType",
    # Exceptions
    "IngestionError", "RateLimitExceededError", "AdapterNotFoundError",
    "ValidationError", "CheckpointError", "RawStorageError",
    # Pipeline
    "IngestionPipeline",
    # Normalization
    "CoordinateNormalizer", "UnitNormalizer", "EpochConverter",
    "NormalizedCoordinates", "NormalizedQuantity",
    # Deduplication
    "DeduplicationManager", "DeduplicationResult",
    # Entity resolution
    "EntityResolver", "EntityMatch",
    # Validators
    "ScientificValidator", "ValidationResult",
    # Enrichment
    "EnrichmentPipeline", "EnrichedRecord",
    # Adapters
    "NasaAdsAdapter", "ArxivAdapter", "ExoplanetArchiveAdapter",
    "MastAdapter", "JplHorizonsAdapter", "GaiaArchiveAdapter", "NoaaSwpcAdapter",
]