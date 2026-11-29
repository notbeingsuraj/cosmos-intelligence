"""Daily research job implementation for COSMOS INTELLIGENCE."""

from datetime import datetime
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import text
import structlog
import asyncio

from cosmos.config import settings
from cosmos.scheduler import get_scheduler, scheduler
from cosmos.scheduler.checkpoints import save_checkpoint, get_latest_checkpoint
from cosmos.logging import get_logger

logger = get_logger(__name__)

JOB_ID = "daily_research"
PHASES = ["ingestion", "literature", "anomaly", "hypothesis", "report"]


async def acquire_job_lock(job_id: str, timeout_seconds: int = 30) -> bool:
    """Acquire PostgreSQL advisory lock for job execution."""
    from cosmos.db.session import get_db
    async for db in get_db():
        try:
            # Use hash of job_id for advisory lock
            lock_id = abs(hash(job_id)) % (2**31)
            result = await db.execute(
                text("SELECT pg_try_advisory_xact_lock(:lock_id)"),
                {"lock_id": lock_id}
            )
            acquired = result.scalar()
            if acquired:
                logger.info("job_lock_acquired", job_id=job_id, lock_id=lock_id)
                return True
            else:
                logger.warning("job_lock_failed", job_id=job_id, lock_id=lock_id)
                return False
        except Exception as e:
            logger.error("job_lock_error", job_id=job_id, error=str(e))
            return False


async def release_job_lock(job_id: str) -> None:
    """Release PostgreSQL advisory lock (automatic on transaction end)."""
    logger.debug("job_lock_released", job_id=job_id)


async def daily_research_job() -> None:
    """Main daily research job - runs all phases sequentially with checkpoints."""
    job_id = JOB_ID
    start_time = datetime.utcnow()
    
    logger.info("daily_research_job_started", job_id=job_id, start_time=start_time.isoformat())
    
    # Acquire lock to prevent overlapping runs
    if not await acquire_job_lock(job_id, settings.scheduler.job_lock_timeout_seconds):
        logger.warning("daily_research_job_skipped_lock_held", job_id=job_id)
        return
    
    try:
        # Check for existing checkpoint to resume
        latest_cp = await get_latest_checkpoint(job_id)
        start_phase_idx = 0
        
        if latest_cp:
            try:
                start_phase_idx = PHASES.index(latest_cp.phase) + 1
                logger.info("resuming_from_checkpoint", job_id=job_id, phase=latest_cp.phase, next_phase=PHASES[start_phase_idx] if start_phase_idx < len(PHASES) else "complete")
            except ValueError:
                pass  # Phase not in list, start from beginning
        
        # Execute phases sequentially
        for i, phase in enumerate(PHASES):
            if i < start_phase_idx:
                continue
                
            phase_start = datetime.utcnow()
            logger.info("phase_started", job_id=job_id, phase=phase, phase_number=i+1, total=len(PHASES))
            
            try:
                # Save checkpoint at phase start
                await save_checkpoint(job_id, phase, 0, {"started_at": phase_start.isoformat()})
                
                # Execute phase with timeout
                await asyncio.wait_for(
                    execute_phase(job_id, phase),
                    timeout=settings.scheduler.max_job_runtime_hours * 3600 / len(PHASES)
                )
                
                # Save checkpoint at phase completion
                await save_checkpoint(job_id, phase, 100, {"completed_at": datetime.utcnow().isoformat()})
                
                logger.info("phase_completed", job_id=job_id, phase=phase, duration_seconds=(datetime.utcnow() - phase_start).total_seconds())
                
            except asyncio.TimeoutError:
                logger.error("phase_timeout", job_id=job_id, phase=phase)
                await save_checkpoint(job_id, phase, -1, {"error": "timeout", "failed_at": datetime.utcnow().isoformat()})
                raise
            except Exception as e:
                logger.error("phase_failed", job_id=job_id, phase=phase, error=str(e))
                await save_checkpoint(job_id, phase, -1, {"error": str(e), "failed_at": datetime.utcnow().isoformat()})
                raise
        
        # All phases complete
        total_duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info("daily_research_job_completed", job_id=job_id, duration_seconds=total_duration)
        
    except Exception as e:
        logger.error("daily_research_job_failed", job_id=job_id, error=str(e))
        raise
    finally:
        await release_job_lock(job_id)


async def execute_phase(job_id: str, phase: str) -> None:
    """Execute a specific research phase. Placeholder for Phase 2+ implementation."""
    logger.info("executing_phase", job_id=job_id, phase=phase)
    
    # Import phase executors (will be implemented in later phases)
    if phase == "ingestion":
        from cosmos.ingestion.pipeline import run_ingestion
        await run_ingestion(job_id)
    elif phase == "literature":
        from cosmos.literature.pipeline import run_literature_analysis
        await run_literature_analysis(job_id)
    elif phase == "anomaly":
        from cosmos.anomaly.pipeline import run_anomaly_detection
        await run_anomaly_detection(job_id)
    elif phase == "hypothesis":
        from cosmos.hypothesis.pipeline import run_hypothesis_generation
        await run_hypothesis_generation(job_id)
    elif phase == "report":
        from cosmos.reporting.pipeline import run_report_generation
        await run_report_generation(job_id)
    
    # Simulate work for now
    await asyncio.sleep(1)
    logger.info("phase_simulated", job_id=job_id, phase=phase)


def schedule_daily_research_job() -> None:
    """Schedule the daily research job at 07:00 Asia/Kolkata (01:30 UTC)."""
    # 07:00 IST = 01:30 UTC
    trigger = CronTrigger(hour=1, minute=30, timezone="UTC")
    
    scheduler.add_job(
        daily_research_job,
        trigger=trigger,
        id=JOB_ID,
        name="Daily Research Job",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=30 * 60,
    )
    
    logger.info("daily_research_job_scheduled", trigger=str(trigger), next_run=scheduler.get_job(JOB_ID).next_run_time if scheduler.get_job(JOB_ID) else None)


async def run_daily_research_now() -> None:
    """Manually trigger the daily research job (for testing)."""
    logger.info("manual_daily_research_triggered")
    await daily_research_job()


def get_job_status() -> dict:
    """Get status of the daily research job."""
    job = scheduler.get_job(JOB_ID)
    if not job:
        return {"status": "not_scheduled"}
    
    return {
        "id": job.id,
        "name": job.name,
        "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        "trigger": str(job.trigger),
    }