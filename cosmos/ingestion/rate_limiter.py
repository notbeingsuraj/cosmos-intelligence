"""Adaptive token bucket rate limiter."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AdaptiveTokenBucket:
    """Adaptive token bucket that adjusts rate based on success/failure signals."""
    
    initial_rate: float  # requests per minute
    max_rate: float      # maximum requests per minute
    min_rate: float = 1.0
    
    # Internal state
    _tokens: float = field(init=False)
    _rate: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    
    # Adaptive state
    _consecutive_success: int = 0
    _consecutive_rate_limits: int = 0
    _consecutive_errors: int = 0
    _last_429_time: float = 0
    
    def __post_init__(self):
        self._rate = self.initial_rate
        self._tokens = self.initial_rate
        self._last_refill = time.monotonic()
    
    def available(self) -> int:
        return int(self._tokens)
    
    async def acquire(self, tokens: int = 1) -> bool:
        async with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False
    
    async def wait_for_token(self, tokens: int = 1) -> None:
        while True:
            if await self.acquire(tokens):
                return
            wait_time = max(0.1, (tokens - self._tokens) / self._rate * 60)
            await asyncio.sleep(wait_time)
    
    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        new_tokens = elapsed * (self._rate / 60.0)
        self._tokens = min(self._rate, self._tokens + new_tokens)
        self._last_refill = now
    
    def record_success(self) -> None:
        self._consecutive_success += 1
        self._consecutive_rate_limits = 0
        self._consecutive_errors = 0
        
        if self._consecutive_success % 10 == 0:
            new_rate = min(self._rate * 1.1, self.max_rate)
            if new_rate != self._rate:
                from cosmos.logging import get_logger
                logger = get_logger(__name__)
                logger.info("rate_limiter_increased", old_rate=self._rate, new_rate=new_rate)
                self._rate = new_rate
    
    def record_rate_limit(self) -> None:
        self._consecutive_rate_limits += 1
        self._consecutive_success = 0
        
        new_rate = max(self._rate * 0.1, self.min_rate)
        logger.warning("rate_limiter_429", old_rate=self._rate, new_rate=new_rate)
        self._rate = new_rate
        self._tokens = min(self._tokens, self._rate)
    
    def record_error(self) -> None:
        self._consecutive_errors += 1
        self._consecutive_success = 0
        
        if self._consecutive_errors >= 3:
            new_rate = max(self._rate * 0.5, self.min_rate)
            logger.warning("rate_limiter_errors", old_rate=self._rate, new_rate=new_rate)
            self._rate = new_rate
            self._tokens = min(self._tokens, self._rate)
    
    def get_status(self) -> dict:
        return {
            "rate": self._rate,
            "max_rate": self.max_rate,
            "available_tokens": int(self._tokens),
            "consecutive_success": self._consecutive_success,
            "consecutive_rate_limits": self._consecutive_rate_limits,
            "consecutive_errors": self._consecutive_errors,
        }