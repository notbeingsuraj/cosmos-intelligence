"""Resource budget management for COSMOS INTELLIGENCE."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional
from enum import Enum
import structlog

from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)


class ResourceType(str, Enum):
    API_CALLS = "api_calls"
    TOKENS = "tokens"
    STORAGE_GB = "storage_gb"
    PROCESSING_TIME_SECONDS = "processing_time_seconds"


@dataclass
class ResourceBudget:
    resource_type: ResourceType
    daily_limit: int
    used: int = 0
    alert_threshold: float = 0.8
    
    @property
    def remaining(self) -> int:
        return max(0, self.daily_limit - self.used)
    
    @property
    def is_exhausted(self) -> bool:
        return self.used >= self.daily_limit
    
    @property
    def is_alert(self) -> bool:
        return self.used / self.daily_limit >= self.alert_threshold if self.daily_limit > 0 else False


class BudgetManager:
    """Central resource budget management for all system resources."""
    
    def __init__(self):
        self.budgets: dict[ResourceType, ResourceBudget] = {
            ResourceType.API_CALLS: ResourceBudget(
                resource_type=ResourceType.API_CALLS,
                daily_limit=10000,  # Configurable via settings
                alert_threshold=0.8,
            ),
            ResourceType.TOKENS: ResourceBudget(
                resource_type=ResourceType.TOKENS,
                daily_limit=settings.llm.daily_token_budget,
                alert_threshold=settings.llm.alert_threshold,
            ),
            ResourceType.STORAGE_GB: ResourceBudget(
                resource_type=ResourceType.STORAGE_GB,
                daily_limit=5,  # 5GB daily ingestion limit
                alert_threshold=0.8,
            ),
            ResourceType.PROCESSING_TIME_SECONDS: ResourceBudget(
                resource_type=ResourceType.PROCESSING_TIME_SECONDS,
                daily_limit=30 * 60,  # 30 minutes daily processing
                alert_threshold=0.8,
            ),
        }
    
    def check_budget(self, resource_type: ResourceType, amount: int = 1) -> bool:
        """Check if resource budget allows allocation."""
        budget = self.budgets.get(resource_type)
        if not budget:
            return True  # No budget defined = unlimited
        
        if budget.remaining < amount:
            logger.warning("budget_exhausted", resource=resource_type.value, remaining=budget.remaining, requested=amount)
            return False
        
        if budget.is_alert:
            logger.warning("budget_alert", resource=resource_type.value, used=budget.used, limit=budget.daily_limit, threshold=budget.alert_threshold)
        
        return True
    
    def consume(self, resource_type: ResourceType, amount: int = 1) -> bool:
        """Consume resource budget."""
        if not self.check_budget(resource_type, amount):
            return False
        
        budget = self.budgets.get(resource_type)
        if budget:
            budget.used += amount
            return True
        return False
    
    def get_status(self) -> dict[str, dict]:
        """Get status of all budgets."""
        return {
            rt.value: {
                "limit": b.daily_limit,
                "used": b.used,
                "remaining": b.remaining,
                "exhausted": b.is_exhausted,
                "alert": b.is_alert,
            }
            for rt, b in self.budgets.items()
        }


# Global instance
_budget_manager: Optional[BudgetManager] = None


def get_budget_manager() -> BudgetManager:
    global _budget_manager
    if _budget_manager is None:
        _budget_manager = BudgetManager()
    return _budget_manager


# Need to import Optional
from typing import Optional