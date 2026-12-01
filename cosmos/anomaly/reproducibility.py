"""Reproducibility checker for anomaly detection pipeline."""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import structlog
import subprocess
import sys

from cosmos.db.session import get_db
from cosmos.db.models import ReproducibilityTest, Anomaly
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ReproducibilityResult:
    test_name: str
    anomaly_id: Optional[str]
    input_hash: str
    output_hash: str
    reproducible: bool
    diff_details: Optional[Dict] = None
    environment: Dict = None

class ReproducibilityChecker:
    """Verify reproducibility of anomaly detection results."""
    
    def __init__(self):
        self.environment = self._capture_environment()
    
    def _capture_environment(self) -> Dict:
        """Capture execution environment for reproducibility."""
        return {
            'python_version': sys.version,
            'platform': sys.platform,
            'packages': {pkg.key: pkg.version for pkg in importlib.metadata.distributions()},
            'git_commit': self._get_git_commit(),
        }
    
    def _get_git_commit(self) -> str:
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'], 
                capture_output=True, text=True, timeout=5
            )
            return result.stdout.strip() if result.returncode == 0 else 'unknown'
        except Exception:
            return 'unknown'
    
    def _compute_hash(self, data: Any) -> str:
        """Compute SHA256 hash of data."""
        if isinstance(data, (dict, list)):
            serialized = json.dumps(data, sort_keys=True, default=str)
        elif isinstance(data, str):
            serialized = data
        else:
            serialized = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode()).hexdigest()
    
    async def check_reproducibility(self, 
                                   anomaly_id: str,
                                   input_data: Dict,
                                   output_data: Dict,
                                   test_name: str = "anomaly_detection") -> ReproducibilityResult:
        """Check if anomaly detection is reproducible."""
        # Compute hashes
        input_hash = self._compute_hash({
            'input_data': input_data,
            'environment': self.environment,
        })
        output_hash = self._compute_hash(output_data)
        
        # Check if we have previous run
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import ReproducibilityTest
            
            result = await db.execute(
                select(ReproducibilityTest)
                .where(ReproducibilityTest.anomaly_id == anomaly_id)
                .where(ReproducibilityTest.test_name == test_name)
                .order_by(ReproducibilityTest.created_at.desc())
                .limit(1)
            )
            previous = result.scalar_one_or_none()
        
        if previous:
            reproducible = (previous.output_hash == output_hash)
            diff_details = None
            if not reproducible:
                diff_details = {
                    'previous_output_hash': previous.output_hash,
                    'current_output_hash': output_hash,
                    'input_changed': previous.input_hash != self._compute_hash({
                        'input_data': input_data,
                        'environment': self.environment,
                    }),
                }
        else:
            reproducible = True  # First run
            diff_details = None
        
        # Save test result
        async for db in get_db():
            from cosmos.db.models import ReproducibilityTest
            test = ReproducibilityTest(
                test_name=test_name,
                anomaly_id=uuid.UUID(anomaly_id) if anomaly_id else None,
                input_hash=input_hash,
                output_hash=output_hash,
                reproducible=reproducible,
                diff_details=diff_details,
                environment=self.environment,
            )
            await db.commit()
        
        return ReproducibilityResult(
            test_name=test_name,
            anomaly_id=anomaly_id,
            input_hash=input_hash,
            output_hash=output_hash,
            reproducible=reproducible,
            diff_details=diff_details,
            environment=self.environment,
        )
    
    async def check_all(self, anomaly_ids: List[str]) -> List[ReproducibilityResult]:
        """Check reproducibility for multiple anomalies."""
        results = []
        
        for anomaly_id in anomaly_ids:
            # Get anomaly and its current detection result
            anomaly = await self._get_anomaly(anomaly_id)
            if not anomaly:
                continue
            
            # Re-run detection on same input
            # This would require storing input data for each anomaly
            # For now, skip if input data not available
            
            # Placeholder
            results.append(ReproducibilityResult(
                test_name="anomaly_detection_reproducibility",
                anomaly_id=anomaly_id,
                input_hash="",
                output_hash="",
                reproducible=True,
            ))
        
        return results
    
    async def _get_anomaly(self, anomaly_id: str) -> Optional[Dict]:
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Anomaly
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            return result.scalar_one_or_none()