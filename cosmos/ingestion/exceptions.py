"""Ingestion exceptions."""

class IngestionError(Exception):
    """Base exception for ingestion errors."""
    pass

class RateLimitExceededError(IngestionError):
    """Raised when rate limit is exceeded and cannot be adapted."""
    pass

class AdapterNotFoundError(IngestionError):
    """Raised when no adapter is registered for a source."""
    pass

class ValidationError(IngestionError):
    """Raised when record validation fails."""
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__(f"Validation failed: {', '.join(errors)}")

class CheckpointError(IngestionError):
    """Raised when checkpoint operations fail."""
    pass

class RawStorageError(IngestionError):
    """Raised when raw storage operations fail."""
    pass