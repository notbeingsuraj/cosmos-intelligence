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


if __name__ == "__main__":
    cli()