"""CLI for COSMOS INTELLIGENCE."""

import asyncio
import click
import structlog
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from cosmos.config import settings
from cosmos.db.session import init_db, close_db
from cosmos.scheduler import init_scheduler, shutdown_scheduler, get_scheduler
from cosmos.scheduler.jobs import run_daily_research_now, get_job_status, schedule_daily_research_job
from cosmos.llm.budget import TokenBudgetManager
from cosmos.core.budget import get_budget_manager
from cosmos.ingestion.pipeline import IngestionPipeline
from cosmos.ingestion.checkpoints import IngestionCheckpointManager
from cosmos.ingestion.registry import create_adapter
from cosmos.logging import setup_logging, get_logger

logger = get_logger(__name__)
console = Console()


@click.group()
@click.option("--log-level", default="INFO", help="Log level")
def cli(log_level: str):
    """COSMOS INTELLIGENCE CLI - Autonomous space research platform."""
    setup_logging(log_level)


@cli.command()
def init_db_cmd():
    """Initialize database tables and run migrations."""
    async def _init():
        await init_db()
        console.print("[green]Database initialized successfully[/green]")
    
    asyncio.run(_init())


@cli.command()
def migrate():
    """Run Alembic migrations."""
    import subprocess
    result = subprocess.run(["alembic", "upgrade", "head"], capture_output=True, text=True)
    if result.returncode == 0:
        console.print("[green]Migrations applied successfully[/green]")
    else:
        console.print(f"[red]Migration failed: {result.stderr}[/red]")
        raise SystemExit(1)


@cli.command()
@click.option("--dry-run", is_flag=True, help="Show what would run without executing")
def run_daily(dry_run: bool):
    """Run the daily research job manually."""
    async def _run():
        await init_db()
        await init_scheduler()
        
        if dry_run:
            console.print("[yellow]DRY RUN: Would execute daily research job[/yellow]")
            status = get_job_status()
            console.print(f"Job status: {status}")
        else:
            console.print("[blue]Starting daily research job...[/blue]")
            await run_daily_research_now()
            console.print("[green]Daily research job completed[/green]")
        
        await shutdown_scheduler()
        await close_db()
    
    asyncio.run(_run())


@cli.command()
def job_status():
    """Show status of scheduled jobs."""
    async def _status():
        await init_scheduler()
        status = get_job_status()
        
        table = Table(title="Job Status")
        table.add_column("Property", style="cyan")
        table.add_column("Value", style="white")
        
        for key, value in status.items():
            table.add_row(key, str(value))
        
        console.print(table)
        await shutdown_scheduler()
    
    asyncio.run(_status())


@cli.command()
def token_budget():
    """Show token budget status."""
    async def _budget():
        manager = TokenBudgetManager()
        budgets = await manager.get_all_budgets()
        
        table = Table(title="Token Budgets")
        table.add_column("Task", style="cyan")
        table.add_column("Budget", style="white")
        table.add_column("Used", style="white")
        table.add_column("Remaining", style="white")
        table.add_column("Alert", style="red")
        
        for task, budget in budgets.items():
            alert = "⚠" if budget.remaining / budget.budget <= (1 - budget.alert_threshold) else "✓"
            table.add_row(
                task,
                str(budget.budget),
                str(budget.used),
                str(budget.remaining),
                alert,
            )
        
        console.print(table)
    
    asyncio.run(_budget())


@cli.command()
def resource_budget():
    """Show all resource budget status."""
    manager = get_budget_manager()
    status = manager.get_status()
    
    table = Table(title="Resource Budgets")
    table.add_column("Resource", style="cyan")
    table.add_column("Limit", style="white")
    table.add_column("Used", style="white")
    table.add_column("Remaining", style="white")
    table.add_column("Exhausted", style="red")
    table.add_column("Alert", style="yellow")
    
    for resource, info in status.items():
        table.add_row(
            resource,
            str(info["limit"]),
            str(info["used"]),
            str(info["remaining"]),
            "✗" if info["exhausted"] else "✓",
            "⚠" if info["alert"] else "✓",
        )
    
    console.print(table)


@cli.command()
@click.option("--host", default="0.0.0.0", help="Host to bind")
@click.option("--port", default=8000, help="Port to bind")
def serve(host: str, port: int):
    """Start the FastAPI server."""
    import uvicorn
    uvicorn.run("cosmos.main:app", host=host, port=port, reload=True)


@cli.group()
def ingest():
    """Data ingestion commands."""
    pass


@ingest.command()
@click.option("--source", help="Specific source to ingest (default: all enabled)")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
@click.option("--limit", type=int, help="Limit records per source")
@click.option("--reset-checkpoint", is_flag=True, help="Clear checkpoint and start fresh")
def run(source: str, dry_run: bool, limit: int, reset_checkpoint: bool):
    """Run ingestion for specified source(s)."""
    async def _run():
        await init_db()
        pipeline = IngestionPipeline()
        
        source_ids = [source] if source else None
        
        if reset_checkpoint and source:
            manager = IngestionCheckpointManager(source)
            await manager.clear_checkpoint(source)
            console.print(f"[yellow]Checkpoint cleared for {source}[/yellow]")
        
        results = await pipeline.run_ingestion(source_ids=source_ids, dry_run=dry_run, limit=limit)
        
        table = Table(title="Ingestion Results")
        table.add_column("Source", style="cyan")
        table.add_column("Status", style="white")
        table.add_column("Fetched", style="white")
        table.add_column("Stored", style="white")
        table.add_column("Duplicates", style="white")
        table.add_column("Errors", style="red")
        
        for src, result in results.items():
            status_color = "green" if result.get("status") == "completed" else "red"
            table.add_row(
                src,
                f"[{status_color}]{result.get('status', 'unknown')}[/{status_color}]",
                str(result.get("fetched", 0)),
                str(result.get("stored", 0)),
                str(result.get("duplicates", 0)),
                str(result.get("errors", 0)),
            )
        
        console.print(table)
    
    asyncio.run(_run())


@ingest.command()
@click.option("--source", required=True, help="Source to check")
def checkpoint(source: str):
    """Show checkpoint status for a source."""
    async def _checkpoint():
        manager = IngestionCheckpointManager(source)
        cp = await manager.get_checkpoint(source)
        
        if cp:
            console.print(f"[green]Checkpoint found for {source}[/green]")
            console.print(f"  Last record: {cp.last_record_id}")
            console.print(f"  Last timestamp: {cp.last_timestamp}")
            console.print(f"  Batch offset: {cp.batch_offset}")
            console.print(f"  Records in batch: {cp.records_in_batch}")
            console.print(f"  Updated: {cp.updated_at}")
        else:
            console.print(f"[yellow]No checkpoint found for {source}[/yellow]")
    
    asyncio.run(_checkpoint())


@ingest.command()
@click.option("--source", required=True, help="Source to check")
def health(source: str):
    """Check health of a source adapter."""
    async def _health():
        adapter = await create_adapter(source, {})
        health = await adapter.health_check()
        
        console.print(f"[cyan]Health check for {source}[/cyan]")
        for key, value in health.items():
            console.print(f"  {key}: {value}")
        
        await adapter.close()
    
    asyncio.run(_health())


if __name__ == "__main__":
    cli()