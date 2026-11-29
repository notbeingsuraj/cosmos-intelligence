"""Token budget management for COSMOS INTELLIGENCE."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, String, Integer, Date, DateTime, select, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from cosmos.db.session import get_db
from cosmos.db.models import TokenUsage
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)


@dataclass
class TokenBudget:
    task: str
    budget: int
    used: int
    remaining: int
    alert_threshold: float
    last_reset: date


class TokenBudgetManager:
    """Manages per-task daily token budgets with alerting."""
    
    def __init__(self):
        self.budgets = {
            "extraction": settings.llm.extraction_budget,
            "hypothesis": settings.llm.hypothesis_budget,
            "report": settings.llm.report_budget,
            "embeddings": settings.llm.embeddings_budget,
        }
        self.alert_threshold = settings.llm.alert_threshold
    
    async def check_budget(self, task: str, estimated_tokens: int = 0) -> bool:
        """Check if task has budget available."""
        budget = self.budgets.get(task, 0)
        if budget <= 0:
            return True  # Unlimited
        
        async for db in get_db():
            today = date.today()
            result = await db.execute(
                select(TokenUsage)
                .where(TokenUsage.task == task)
                .where(TokenUsage.usage_date == today)
            )
            usage = result.scalar_one_or_none()
            
            used = usage.tokens_used if usage else 0
            remaining = budget - used
            
            if remaining < estimated_tokens:
                return False
            
            # Check alert threshold
            if remaining / budget <= (1 - self.alert_threshold):
                logger.warning("token_budget_alert", task=task, used=used, budget=budget, remaining=remaining, threshold=self.alert_threshold)
            
            return True
    
    async def record_usage(self, task: str, tokens: int, calls: int = 1) -> None:
        """Record token usage for a task."""
        async for db in get_db():
            today = date.today()
            from sqlalchemy.dialects.postgresql import insert
            
            stmt = insert(TokenUsage).values(
                task=task,
                usage_date=today,
                tokens_used=tokens,
                calls_made=calls,
            ).on_conflict_do_update(
                index_elements=["task", "usage_date"],
                set_={
                    "tokens_used": TokenUsage.tokens_used + tokens,
                    "calls_made": TokenUsage.calls_made + calls,
                    "updated_at": datetime.utcnow(),
                },
            )
            await db.execute(stmt)
            await db.commit()
    
    async def get_budget_status(self, task: str) -> TokenBudget:
        """Get current budget status for a task."""
        budget = self.budgets.get(task, 0)
        
        async for db in get_db():
            today = date.today()
            result = await db.execute(
                select(TokenUsage)
                .where(TokenUsage.task == task)
                .where(TokenUsage.usage_date == today)
            )
            usage = result.scalar_one_or_none()
            
            used = usage.tokens_used if usage else 0
            calls = usage.calls_made if usage else 0
            
            return TokenBudget(
                task=task,
                budget=budget,
                used=used,
                remaining=max(0, budget - used),
                alert_threshold=self.alert_threshold,
                last_reset=today,
            )
    
    async def get_all_budgets(self) -> dict[str, TokenBudget]:
        """Get budget status for all tasks."""
        return {task: await self.get_budget_status(task) for task in self.budgets.keys()}


# Need to import datetime
from datetime import datetime, date