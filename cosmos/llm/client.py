"""OpenRouter client with Instructor for structured output and token budget enforcement."""

from typing import Any, Optional, TypeVar, Generic
from pydantic import BaseModel
import instructor
from openai import AsyncOpenAI
import tiktoken
import structlog

from cosmos.config import settings
from cosmos.llm.budget import TokenBudgetManager
from cosmos.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class OpenRouterClient:
    """OpenRouter client with Instructor for structured output and token budget enforcement."""
    
    def __init__(self):
        self.client = instructor.from_openai(
            AsyncOpenAI(
                api_key=settings.llm.openrouter_api_key,
                base_url=settings.llm.openrouter_base_url,
                timeout=60.0,
            ),
            mode=instructor.Mode.JSON,
        )
        self.budget_manager = TokenBudgetManager()
        self.encoding = tiktoken.get_encoding("cl100k_base")
    
    def _estimate_tokens(self, text: str) -> int:
        return len(self.encoding.encode(text))
    
    def _get_model_for_task(self, task: str) -> str:
        """Get the configured model for a specific task."""
        model_map = {
            "extraction": settings.llm.extraction_model,
            "hypothesis": settings.llm.hypothesis_model,
            "report": settings.llm.hypothesis_model,  # Use same as hypothesis for reasoning
            "embeddings": settings.llm.embedding_model,
        }
        return model_map.get(task, settings.llm.extraction_model)
    
    async def complete(
        self,
        task: str,
        messages: list[dict[str, str]],
        response_model: type[T],
        max_tokens: int = 4000,
        temperature: float = 0.1,
    ) -> T:
        """Complete with structured output and budget enforcement."""
        model = self._get_model_for_task(task)
        
        # Estimate tokens
        prompt_text = " ".join(m["content"] for m in messages)
        estimated_tokens = self._estimate_tokens(prompt_text) + max_tokens
        
        # Check budget
        if not await self.budget_manager.check_budget(task, estimated_tokens):
            raise BudgetExceededError(f"Token budget exceeded for task: {task}")
        
        logger.info("llm_request", task=task, model=model, estimated_tokens=estimated_tokens)
        
        try:
            response = await self.client.chat.completions.create(
                model=model,
                messages=messages,
                response_model=response_model,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            
            # Record actual usage (approximate from response)
            response_text = response.model_dump_json() if hasattr(response, "model_dump_json") else str(response)
            actual_tokens = self._estimate_tokens(prompt_text + response_text)
            
            await self.budget_manager.record_usage(task, actual_tokens)
            
            logger.info("llm_response", task=task, model=model, tokens_used=actual_tokens)
            return response
            
        except Exception as e:
            logger.error("llm_request_failed", task=task, model=model, error=str(e))
            raise
    
    async def embed(self, task: str, texts: list[str]) -> list[list[float]]:
        """Generate embeddings with budget enforcement."""
        model = self._get_model_for_task("embeddings")
        
        # Estimate tokens
        total_text = " ".join(texts)
        estimated_tokens = self._estimate_tokens(total_text)
        
        if not await self.budget_manager.check_budget("embeddings", estimated_tokens):
            raise BudgetExceededError("Token budget exceeded for embeddings")
        
        logger.info("embedding_request", task=task, model=model, count=len(texts), estimated_tokens=estimated_tokens)
        
        try:
            response = await self.client.embeddings.create(
                model=model,
                input=texts,
            )
            
            embeddings = [d.embedding for d in response.data]
            actual_tokens = response.usage.total_tokens if response.usage else estimated_tokens
            
            await self.budget_manager.record_usage("embeddings", actual_tokens)
            
            logger.info("embedding_response", task=task, model=model, count=len(embeddings), tokens_used=actual_tokens)
            return embeddings
            
        except Exception as e:
            logger.error("embedding_request_failed", task=task, model=model, error=str(e))
            raise
    
    async def stream(
        self,
        task: str,
        messages: list[dict[str, str]],
        response_model: type[T],
        max_tokens: int = 4000,
        temperature: float = 0.1,
    ):
        """Stream structured output (for long responses)."""
        model = self._get_model_for_task(task)
        
        estimated_tokens = self._estimate_tokens(" ".join(m["content"] for m in messages)) + max_tokens
        
        if not await self.budget_manager.check_budget(task, estimated_tokens):
            raise BudgetExceededError(f"Token budget exceeded for task: {task}")
        
        # Note: Instructor streaming is more complex, return regular complete for now
        return await self.complete(task, messages, response_model, max_tokens, temperature)


class BudgetExceededError(Exception):
    """Raised when token budget is exceeded."""
    pass


# Global client instance
_client: Optional[OpenRouterClient] = None


def get_llm_client() -> OpenRouterClient:
    global _client
    if _client is None:
        _client = OpenRouterClient()
    return _client


# Need to import Optional
from typing import Optional