"""Graceful degradation for COSMOS INTELLIGENCE."""

from enum import Enum
from typing import Any, Callable, Optional, TypeVar
from functools import wraps
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)


class DegradationLevel(str, Enum):
    FULL = "full"           # All features available
    REDUCED = "reduced"     # LLM features disabled, deterministic only
    MINIMAL = "minimal"     # Only core ingestion + storage
    OFFLINE = "offline"     # No external dependencies


T = TypeVar("T")


class GracefulDegradation:
    """Manages graceful degradation when external services are unavailable."""
    
    def __init__(self):
        self.level = DegradationLevel.FULL
        self.llm_available = True
        self.external_apis_available = True
    
    def set_llm_unavailable(self, reason: str = "LLM service unavailable") -> None:
        """Mark LLM as unavailable, triggering reduced mode."""
        if self.llm_available:
            logger.warning("llm_degraded", reason=reason)
            self.llm_available = False
            self.level = DegradationLevel.REDUCED
    
    def set_llm_available(self) -> None:
        """Mark LLM as available again."""
        if not self.llm_available:
            logger.info("llm_restored")
            self.llm_available = True
            # Recalculate level
            if self.external_apis_available:
                self.level = DegradationLevel.FULL
            else:
                self.level = DegradationLevel.MINIMAL
    
    def set_external_apis_unavailable(self, reason: str = "External API unavailable") -> None:
        """Mark external APIs as unavailable."""
        if self.external_apis_available:
            logger.warning("external_apis_degraded", reason=reason)
            self.external_apis_available = False
            if not self.llm_available:
                self.level = DegradationLevel.MINIMAL
            else:
                self.level = DegradationLevel.REDUCED
    
    def set_external_apis_available(self) -> None:
        """Mark external APIs as available again."""
        if not self.external_apis_available:
            logger.info("external_apis_restored")
            self.external_apis_available = True
            if self.llm_available:
                self.level = DegradationLevel.FULL
            else:
                self.level = DegradationLevel.REDUCED
    
    def should_use_llm(self) -> bool:
        """Check if LLM features should be used."""
        return self.llm_available and self.level in (DegradationLevel.FULL, DegradationLevel.REDUCED)
    
    def should_use_external_apis(self) -> bool:
        """Check if external API calls should be made."""
        return self.external_apis_available and self.level != DegradationLevel.OFFLINE
    
    def get_fallback_message(self, feature: str) -> str:
        """Get appropriate fallback message for degraded feature."""
        messages = {
            DegradationLevel.FULL: "",
            DegradationLevel.REDUCED: f"{feature} unavailable - LLM synthesis disabled, using deterministic analysis only",
            DegradationLevel.MINIMAL: f"{feature} unavailable - running in minimal mode (core ingestion + storage only)",
            DegradationLevel.OFFLINE: f"{feature} unavailable - system offline",
        }
        return messages.get(self.level, "")


def with_graceful_degradation(
    feature: str,
    fallback: Optional[Callable[..., Any]] = None,
    require_llm: bool = False,
    require_external_apis: bool = False,
):
    """Decorator for graceful degradation of features."""
    degradation = get_degradation_manager()
    
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> T:
            # Check if we should execute
            if require_llm and not degradation.should_use_llm():
                msg = degradation.get_fallback_message(feature)
                logger.info("feature_degraded_llm", feature=feature, level=degradation.level.value)
                if fallback:
                    return await fallback(*args, **kwargs)
                raise ServiceDegradedError(f"{feature}: {msg}")
            
            if require_external_apis and not degradation.should_use_external_apis():
                msg = degradation.get_fallback_message(feature)
                logger.info("feature_degraded_external", feature=feature, level=degradation.level.value)
                if fallback:
                    return await fallback(*args, **kwargs)
                raise ServiceDegradedError(f"{feature}: {msg}")
            
            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                # On certain errors, trigger degradation
                if "timeout" in str(e).lower() or "connection" in str(e).lower():
                    if require_llm:
                        degradation.set_llm_unavailable(str(e))
                    if require_external_apis:
                        degradation.set_external_apis_unavailable(str(e))
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> T:
            if require_llm and not degradation.should_use_llm():
                msg = degradation.get_fallback_message(feature)
                logger.info("feature_degraded_llm", feature=feature, level=degradation.level.value)
                if fallback:
                    return fallback(*args, **kwargs)
                raise ServiceDegradedError(f"{feature}: {msg}")
            
            if require_external_apis and not degradation.should_use_external_apis():
                msg = degradation.get_fallback_message(feature)
                logger.info("feature_degraded_external", feature=feature, level=degradation.level.value)
                if fallback:
                    return fallback(*args, **kwargs)
                raise ServiceDegradedError(f"{feature}: {msg}")
            
            try:
                return func(*args, **kwargs)
            except Exception as e:
                if "timeout" in str(e).lower() or "connection" in str(e).lower():
                    if require_llm:
                        degradation.set_llm_unavailable(str(e))
                    if require_external_apis:
                        degradation.set_external_apis_unavailable(str(e))
                raise
        
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


class ServiceDegradedError(Exception):
    """Raised when a service is degraded and no fallback available."""
    pass


# Global instance
_degradation_manager: Optional[GracefulDegradation] = None


def get_degradation_manager() -> GracefulDegradation:
    global _degradation_manager
    if _degradation_manager is None:
        _degradation_manager = GracefulDegradation()
    return _degradation_manager


# Need to import Optional
from typing import Optional