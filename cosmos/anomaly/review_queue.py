"""Human review queue for flagged anomalies."""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import heapq
import structlog

from cosmos.anomaly.filtering import FilterConfig, FilterResult
from cosmos.logging import get_logger

logger = get_logger(__name__)

class ReviewStatus(str, Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DEFERRED = "deferred"

@dataclass
class ReviewItem:
    anomaly: Dict
    filter_result: FilterResult
    added_at: datetime
    priority: float
    assigned_to: Optional[str] = None
    status: ReviewStatus = ReviewStatus.PENDING
    review_notes: str = ""
    reviewed_at: Optional[datetime] = None
    reviewed_by: Optional[str] = None

class ReviewQueue:
    """Manage human review queue for flagged anomalies."""
    
    def __init__(self, config: Optional[FilterConfig] = None):
        self.config = config or FilterConfig()
        self.queue: List[ReviewItem] = []
    
    def add_to_review(self, anomaly: Dict, filter_result: FilterResult):
        """Add anomaly to review queue."""
        review_item = ReviewItem(
            anomaly=anomaly,
            filter_result=filter_result,
            added_at=datetime.utcnow(),
            priority=self._calculate_priority(filter_result),
        )
        self.queue.append(review_item)
        
        # Sort by priority (highest first)
        self.queue.sort(key=lambda x: x.priority, reverse=True)
        
        # Trim if over limit
        if len(self.queue) > self.config.review_queue_limit:
            self.queue = self.queue[:self.config.review_queue_limit]
    
    def _calculate_priority(self, filter_result: FilterResult) -> float:
        """Calculate review priority (higher = more urgent)."""
        priority = 0.0
        
        # High confidence but rejected = high priority (potential false negative)
        if filter_result.final_decision == 'reject' and filter_result.confidence > 0.7:
            priority += 10
        
        # Low confidence but accepted = high priority (potential false positive)
        if filter_result.final_decision == 'accept' and filter_result.confidence < 0.3:
            priority += 10
        
        # Borderline cases
        if filter_result.final_decision == 'review':
            priority += 5
        
        # High significance anomalies get priority
        try:
            sig = filter_result.anomaly.get('significance', '')
            if 'sigma' in str(sig).lower():
                sigma = float(str(sig).replace('σ', '').replace('sigma', ''))
                if sigma > 5:
                    priority += 5
        except:
            pass
        
        return priority
    
    def get_next_for_review(self) -> Optional[Dict]:
        """Get next anomaly for human review."""
        if self.queue:
            item = self.queue.pop(0)
            item.status = ReviewStatus.IN_REVIEW
            return item
        return None
    
    def submit_review(self, anomaly_id: str, decision: str, reviewer: str, notes: str = ""):
        """Submit human review decision."""
        for item in self.queue:
            if item.anomaly['anomaly_id'] == anomaly_id:
                item.status = ReviewStatus(decision)
                item.reviewed_by = reviewer
                item.review_notes = notes
                item.reviewed_at = datetime.utcnow()
                return True
        return False
    
    def get_queue_stats(self) -> Dict:
        return {
            'total': len(self.queue),
            'pending': len([i for i in self.queue if i.status == ReviewStatus.PENDING]),
            'in_review': len([i for i in self.queue if i.status == ReviewStatus.IN_REVIEW]),
            'completed': len([i for i in self.queue if i.status in (ReviewStatus.ACCEPTED, ReviewStatus.REJECTED)]),
        }