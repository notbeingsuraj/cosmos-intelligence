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


@cli.group()
def anomaly():
    """Anomaly detection and analysis commands."""
    pass


@anomaly.group()
def lightcurve():
    """Light curve anomaly detection commands."""
    pass


@lightcurve.command()
@click.option("--target-id", required=True, help="Target ID (TIC/KIC)")
@click.option("--mission", default="TESS", type=click.Choice(["TESS", "Kepler"]))
@click.option("--sector", type=int, help="TESS sector")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def detect(target_id: str, mission: str, sector: int, dry_run: bool):
    """Detect anomalies in a target's light curves."""
    async def _detect():
        from cosmos.anomaly.light_curve import LightCurvePipeline
        pipeline = LightCurvePipeline()
        await pipeline.initialize()
        
        if dry_run:
            console.print("[yellow]DRY RUN: Would execute anomaly detection[/yellow]")
        else:
            console.print("[blue]Starting anomaly detection...[/blue]")
            result = await pipeline.process_target(target_id, mission=mission, sector=sector, dry_run=dry_run)
            console.print(f"[green]Anomalies found: {len(result.anomalies)}[/green]")
            console.print(f"Processing time: {result.processing_time:.1f}s")
        
        await pipeline.preprocessor.close()
    
    asyncio.run(_detect())


@lightcurve.command()
@click.option("--sector", type=int, required=True, help="TESS sector")
@click.option("--limit", type=int, help="Limit targets")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def sector(sector: int, limit: int, dry_run: bool):
    """Process all targets in a TESS sector."""
    async def _sector():
        from cosmos.anomaly.light_curve import LightCurvePipeline
        pipeline = LightCurvePipeline()
        await pipeline.initialize()
        
        if dry_run:
            console.print("[yellow]DRY RUN: Would execute sector analysis[/yellow]")
        else:
            console.print("[blue]Starting sector analysis...[/blue]")
            result = await pipeline.process_sector(sector, limit=limit)
            console.print(f"[green]Sector {sector} complete[/green]")
            console.print(f"Targets: {result['processed']}, Anomalies: {result['total_anomalies']}")
        
        await pipeline.preprocessor.close()
    
    asyncio.run(_sector())


@lightcurve.command()
@click.option("--source-id", required=True, help="Source ID to check")
def health(source_id: str):
    """Check health of a source adapter."""
    async def _health():
        from cosmos.ingestion.registry import create_adapter
        adapter = await create_adapter(source_id, {})
        health = await adapter.health_check()
        
        console.print(f"[cyan]Health check for {source_id}[/cyan]")
        for key, value in health.items():
            console.print(f"  {key}: {value}")
        
        await adapter.close()
    
    asyncio.run(_health())


@anomaly.group()
def solar():
    """Solar wind and geomagnetic anomaly commands."""
    pass


@solar.command()
@click.option("--hours", default=24, help="Hours of data to analyze")
@click.option("--source", multiple=True, default=['NOAA_SWPC'], help="Data source")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def run(hours: int, source: list, dry_run: bool):
    """Run solar wind anomaly detection."""
    async def _run():
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        pipeline = SolarWindPipeline()
        await pipeline.initialize()
        
        if dry_run:
            console.print("[yellow]DRY RUN: Would execute solar wind analysis[/yellow]")
        else:
            console.print("[blue]Starting solar wind analysis...[/blue]")
            result = await pipeline.run_solar_wind_job(hours_back=hours, sources=sources, dry_run=dry_run)
            console.print(f"[green]Anomalies: {len(result.anomalies)}[/green]")
            console.print(f"Storms: {len(result.storms)}")
            console.print(f"Correlations: {len(result.correlations)}")
            console.print(f"Time: {result.processing_time:.1f}s")
        
        await pipeline.preprocessor.close()
    
    asyncio.run(_run())


@solar.command()
@click.option("--start", required=True, help="Start date (YYYY-MM-DD)")
@click.option("--end", required=True, help="End date (YYYY-MM-DD)")
def historical(start: str, end: str):
    """Run historical analysis for baseline building."""
    async def _historical():
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        pipeline = SolarWindPipeline()
        await pipeline.initialize()
        result = await pipeline.run_historical_analysis(days_back=(end - start).days)
        console.print(f"[green]Historical analysis complete[/green]")
        console.print(f"Result: {result}")
    
    asyncio.run(_historical())


@solar.command()
@click.option("--start", required=True, help="Start date (YYYY-MM-DD)")
@click.option("--end", required=True, help="End date (YYYY-MM-DD)")
def storms(start: str, end: str):
    """List geomagnetic storms in date range."""
    async def _storms():
        from cosmos.db.session import get_db
        from cosmos.db.models import GeomagneticStorm
        from sqlalchemy import select, and_
        
        async for db in get_db():
            result = await db.execute(
                select(GeomagneticStorm).where(
                    and_(
                        GeomagneticStorm.start_time >= start,
                        GeomagneticStorm.start_time <= end
                    )
                ).order_by(GeomagneticStorm.start_time.desc())
            )
            storms = result.scalars().all()
            
            table = Table(title=f"Geomagnetic Storms ({start} to {end})")
            table.add_column("Start", style="cyan")
            table.add_column("End", style="white")
            table.add_column("Peak Kp", style="red")
            table.add_column("Type", style="yellow")
            table.add_column("Duration (h)", style="green")
            
            for storm in storms:
                table.add_row(
                    storm.start_time.isoformat(),
                    storm.end_time.isoformat() if storm.end_time else "Ongoing",
                    f"{storm.peak_kp:.1f}",
                    storm.storm_type,
                    str(storm.duration_hours) if storm.duration_hours else "N/A",
                )
            
            console.print(table)
    
    asyncio.run(_storms())


@solar.command()
@click.option("--solar-param", required=True, type=click.Choice(['speed', 'density', 'bz', 'bt', 'pressure']))
@click.option("--geo-param", required=True, type=click.Choice(['kp', 'dst', 'ap', 'ae']))
@click.option("--hours", default=168, help="Hours of data (default 1 week)")
def correlate(solar_param: str, geo_param: str, hours: int):
    """Compute solar wind - geomagnetic correlation."""
    async def _correlate():
        from cosmos.anomaly.solar_correlation import SolarWindCorrelationEngine
        from cosmos.anomaly.solar_preprocessing import SolarWindPreprocessor
        from cosmos.anomaly.adapters.noaa_swpc import NoaaSwpcAdapter
        
        preprocessor = SolarWindPreprocessor()
        adapter = NoaaSwpcAdapter('noaa_swpc', {})
        
        solar_data = await adapter.fetch_recent(hours=hours)
        solar_data = preprocessor.resample_to_grid(solar_data)
        solar_data = preprocessor.compute_derived_quantities(solar_data)
        
        geo_adapter = await create_adapter('noaa_swpc', {})
        geo_data = await geo_adapter.fetch_geomagnetic(hours=hours)
        geo_data = preprocessor.resample_geomagnetic(geo_data)
        
        engine = SolarWindCorrelationEngine()
        result = engine.analyze_solar_geomagnetic_coupling(solar_data, geo_data)
        
        console.print(f"[cyan]Solar Wind - Geomagnetic Coupling Analysis[/cyan]")
        for name, result in result['couplings'].items():
            if result.get('significant'):
                console.print(f"  {name}: r={result['peak_correlation']:.3f}, lag={result['peak_lag_minutes']}min, p={result['p_value']:.2e}")
        
        if 'strongest_coupling' in result:
            sc = result['strongest_coupling']
            console.print(f"[green]Strongest: {sc[0]} (r={sc[1]['peak_correlation']:.3f})[/green]")
    
    asyncio.run(_correlate())


@anomaly.group()
def gaia():
    """Gaia anomaly detection commands."""
    pass


@gaia.command()
@click.option("--ra", required=True, type=float, help="Right Ascension (degrees)")
@click.option("--dec", required=True, type=float, help="Declination (degrees)")
@click.option("--radius", default=1.0, help="Search radius (degrees)")
@click.option("--max-stars", default=10000, help="Max stars to analyze")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def cone(ra: float, dec: float, radius: float, max_stars: int, dry_run: bool):
    """Analyze a cone region for Gaia outliers."""
    async def _cone():
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        pipeline = GaiaAnomalyPipeline()
        await pipeline.initialize()
        result = await pipeline.analyze_cone(ra, dec, radius, max_stars, 
                                            validate=True, save_to_db=not dry_run)
        
        console.print(f"[green]Gaia cone analysis complete[/green]")
        console.print(f"Region: RA={ra:.3f}, Dec={dec:.3f}, Radius={radius}°")
        console.print(f"Outliers found: {result['outliers_found']}")
        
        if result['outliers']:
            table = Table(title="Detected Outliers")
            table.add_column("Type", style="cyan")
            table.add_column("Source ID", style="white")
            table.add_column("RA", style="white")
            table.add_column("Dec", style="white")
            table.add_column("Confidence", style="green")
            
            for o in result['outliers'][:20]:
                table.add_row(
                    o.get('anomaly_type', 'unknown'),
                    o.get('source_id', 'N/A')[:12],
                    f"{o.get('coordinates', {}).get('ra', 0):.4f}",
                    f"{o.get('coordinates', {}).get('dec', 0):.4f}",
                    f"{o.get('confidence', 0):.2f}",
                )
            console.print(table)
        
        if result['validations']:
            table = Table(title="Catalog Validations")
            table.add_column("Anomaly ID", style="cyan")
            table.add_column("NSS", style="white")
            table.add_column("SB9", style="white")
            table.add_column("Hipparcos", style="white")
            table.add_column("Overall", style="green")
            
            for v in result['validations']:
                table.add_row(
                    v['anomaly_id'][:8],
                    "✓" if v['nss_confirmed'] else "✗",
                    "✓" if v['sb9_confirmed'] else "✗",
                    "✓" if v['hipparcos_confirmed'] else "✗",
                    f"{v['overall_confidence']:.2f}",
                )
            console.print(table)
    
    asyncio.run(_cone())


@gaia.command()
@click.option("--ra-min", required=True, type=float)
@click.option("--ra-max", required=True, type=float)
@click.option("--dec-min", required=True, type=float)
@click.option("--dec-max", required=True, type=float)
@click.option("--step", default=1.0, help="Grid step (degrees)")
@click.option("--radius", default=0.5, help="Cone radius (degrees)")
def grid(ra_min: float, ra_max: float, dec_min: float, dec_max: float, step: float, radius: float):
    """Scan a grid of cone regions."""
    async def _grid():
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        pipeline = GaiaAnomalyPipeline()
        await pipeline.initialize()
        results = await pipeline.scan_region_grid(ra_min, ra_max, dec_min, dec_max, step, radius)
        
        total_outliers = sum(r['outliers_found'] for r in results)
        console.print(f"[green]Grid scan complete[/green]")
        console.print(f"Cones scanned: {len(results)}")
        console.print(f"Total outliers: {total_outliers}")
    
    asyncio.run(_grid())


@gaia.command()
@click.option("--source-id", required=True, help="Gaia source ID")
def validate(source_id: str):
    """Validate a specific source against catalogs."""
    async def _validate():
        from cosmos.anomaly.gaia_validation import GaiaValidator
        from cosmos.anomaly.gaia_query import GaiaQueryEngine
        
        query_engine = GaiaQueryEngine()
        await query_engine.initialize()
        
        # Fetch the source
        # This would need a direct query by source_id
        
        validator = GaiaValidator()
        await validator.initialize()
        
        # Run validation
        results = await validator.validate_all([source_id])
        
        for r in results:
            console.print(f"[cyan]Validation for {r['anomaly_id']}[/cyan]")
            console.print(f"  NSS: {'✓' if r['nss_confirmed'] else '✗'}")
            console.print(f"  SB9: {'✓' if r['sb9_confirmed'] else '✗'}")
            console.print(f"  Hipparcos: {'✓' if r['hipparcos_confirmed'] else '✗'}")
            console.print(f"  Overall confidence: {r['overall_confidence']:.2f}")
    
    asyncio.run(_validate())


@anomaly.group()
def correlate():
    """Cross-dataset correlation commands."""
    pass


@correlate.command()
@click.option("--hours", default=24, help="Hours of data to correlate")
@click.option("--dataset", multiple=True, help="Specific datasets (default: all)")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def run(hours: int, dataset: list, dry_run: bool):
    """Run cross-dataset correlation pipeline."""
    async def _correlate():
        from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
        pipeline = CorrelationPipeline()
        result = await pipeline.build_correlations(hours_back=hours, datasets=datasets or None, dry_run=dry_run)
        
        console.print(f"[green]Correlation pipeline complete[/green]")
        console.print(f"Cross-links created: {result['cross_links_created']}")
        console.print(f"Correlations computed: {result['correlations_computed']}")
        console.print(f"Baselines updated: {result['baselines_updated']}")
        console.print(f"Coupling changes: {result['coupling_changes']}")
        console.print(f"Time: {result['processing_time']:.1f}s")
    
    asyncio.run(_correlate())


@correlate.command()
@click.option("--anomaly-id", required=True, help="Anomaly ID")
@click.option("--hops", default=2, help="Network hops")
def network(anomaly_id: str, hops: int):
    """Show correlation network around an anomaly."""
    async def _network():
        from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
        pipeline = CorrelationPipeline()
        network = await pipeline.get_correlation_network(anomaly_id, hops=hops)
        
        console.print(f"[cyan]Correlation network for {anomaly_id}[/cyan]")
        console.print(f"Nodes: {len(network['nodes'])}")
        console.print(f"Edges: {len(network['edges'])}")
        
        table = Table(title="Connected Anomalies")
        table.add_column("Anomaly ID", style="cyan")
        table.add_column("Method", style="white")
        table.add_column("Dataset", style="white")
        table.add_column("Object", style="white")
        
        for node_id, info in network['nodes'].items():
            table.add_row(node_id[:8], info['method'], info['dataset'], info['object'] or 'N/A')
        
        console.print(table)
        
        if network['edges']:
            table = Table(title="Links")
            table.add_column("Source", style="cyan")
            table.add_column("Target", style="white")
            table.add_column("Type", style="white")
            table.add_column("Correlation", style="green")
            table.add_column("Lag (min)", style="yellow")
            
            for edge in network['edges']:
                table.add_row(
                    edge['source'][:8],
                    edge['target'][:8],
                    edge['link_type'],
                    f"{edge['correlation']:.3f}" if edge['correlation'] else 'N/A',
                    str(edge['lag_minutes']) if edge['lag_minutes'] else 'N/A',
                )
            console.print(table)
    
    asyncio.run(_network())


@correlate.command()
@click.option("--dataset-1", required=True, help="First dataset")
@click.option("--param-1", required=True, help="Parameter in dataset 1")
@click.option("--dataset-2", required=True, help="Second dataset")
@click.option("--param-2", required=True, help="Parameter in dataset 2")
@click.option("--hours", default=168, help="Hours of data (default 1 week)")
def pair(dataset_1: str, param_1: str, dataset_2: str, param_2: str, hours: int):
    """Compute correlation between two dataset parameters."""
    async def _pair():
        from cosmos.anomaly.correlation_engine import CorrelationEngine
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        from cosmos.anomaly.light_curve import LightCurvePipeline
        
        # Would fetch data and compute correlation
        console.print(f"[yellow]Pair correlation not fully implemented yet[/yellow]")
        console.print(f"  {dataset_1}.{param_1} vs {dataset_2}.{param_2}")
        console.print(f"  Hours: {hours}")
    
    asyncio.run(_pair())


@correlate.command()
@click.option("--dataset-1", required=True)
@click.option("--param-1", required=True)
@click.option("--dataset-2", required=True)
@click.option("--param-2", required=True)
@click.option("--hours", default=168, help="Hours of baseline data")
def baseline(dataset_1: str, param_1: str, dataset_2: str, param_2: str, hours: int):
    """Update correlation baseline for a parameter pair."""
    async def _baseline():
        console.print(f"[yellow]Baseline update not fully implemented[/yellow]")
        console.print(f"  {dataset_1}.{param_1} vs {dataset_2}.{param_2}")
        console.print(f"  Hours: {hours}")
    
    asyncio.run(_baseline())


@anomaly.group()
def validate():
    """Anomaly validation commands."""
    pass


@validate.command()
@click.option("--method", type=click.Choice(['synthetic', 'historical', 'crossval', 'reproducibility', 'all']), default='all')
@click.option("--anomaly-id", multiple=True, help="Specific anomaly IDs to validate")
@click.option("--n-injections", default=100, help="Number of synthetic injections")
def run(method: str, anomaly_id: tuple, n_injections: int):
    """Run validation suite."""
    async def _validate():
        from cosmos.anomaly.validator import AnomalyValidator
        validator = AnomalyValidator({
            'n_injections': n_injections,
            'injection_types': ['transit', 'outlier', 'flare', 'artifact'],
        })
        
        anomaly_ids = list(anomaly_id) if anomaly_id else None
        
        if method in ('synthetic', 'all'):
            console.print("[blue]Running synthetic injection validation...[/blue]")
            result = await validator.synthetic_validator.run_all_tests()
            for r in result:
                status = "PASS" if r['passed'] else "FAIL"
                console.print(f"  {r['test_type']}: {status} (F1={r['f1']:.3f}, Prec={r['precision']:.3f}, Rec={r['recall']:.3f})")
        
        if method in ('historical', 'all'):
            console.print("[blue]Running historical reproduction validation...[/blue]")
            result = await validator.historical_validator.run_all_tests()
            for r in result:
                status = "PASS" if r['passed'] else "FAIL"
                console.print(f"  {r['name']}: {status}")
        
        if method in ('crossval', 'all'):
            console.print("[blue]Running cross-validation...[/blue]")
            anomaly_ids = list(anomaly_id) if anomaly_id else None
            results = await validator.run_cross_validation(anomaly_ids)
            for r in results:
                console.print(f"  {r.get('validation_type', 'unknown')}: {r.get('agreement', 'N/A')}")
        
        if method in ('reproducibility', 'all'):
            console.print("[blue]Running reproducibility checks...[/blue]")
            from cosmos.anomaly.reproducibility import ReproducibilityChecker
            checker = ReproducibilityChecker()
            anomaly_ids = list(anomaly_id) if anomaly_id else None
            results = await checker.check_all(anomaly_ids)
            for r in results:
                status = "REPRODUCIBLE" if r.reproducible else "CHANGED"
                console.print(f"  {r.test_name} ({r.anomaly_id[:8] if r.anomaly_id else 'N/A'}): {status}")
        
        if method == 'all':
            # Overall summary
            console.print("[green]Validation complete[/green]")
    
    asyncio.run(_validate())


@validate.command()
@click.option("--anomaly-id", required=True, help="Anomaly ID")
def confidence(anomaly_id: str):
    """Show confidence score for an anomaly."""
    async def _confidence():
        from cosmos.anomaly.confidence_scorer import ConfidenceScorer
        from cosmos.db.session import get_db
        from cosmos.db.models import Anomaly
        
        async for db in get_db():
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            anomaly = result.scalar_one_or_none()
            
            if not anomaly:
                console.print(f"[red]Anomaly not found: {anomaly_id}[/red]")
                return
            
            scorer = ConfidenceScorer()
            score = scorer.score_anomaly({
                'id': str(anomaly.id),
                'detection_method': anomaly.detection_method,
                'anomaly_type': anomaly.anomaly_type,
                'significance': anomaly.significance,
                'deviation_score': anomaly.deviation_score,
                'anomaly_metadata': anomaly.anomaly_metadata,
                'evidence': anomaly.evidence,
                'confidence': anomaly.confidence,
            }, {})
            
            console.print(f"[cyan]Confidence for {anomaly_id}[/cyan]")
            console.print(f"  Level: {score.level.value}")
            console.print(f"  Score: {score.score:.3f}")
            console.print(f"  Badge: {scorer.get_confidence_badge(score.level)}")
            console.print(f"  Reasoning: {score.reasoning}")
            console.print(f"  Factors:")
            for k, v in score.factors.__dict__.items():
                console.print(f"    {k}: {v:.3f}")
    
    asyncio.run(_confidence())


@validate.command()
@click.option("--anomaly-id", multiple=True, help="Anomaly IDs to check")
def reproduce(anomaly_id: tuple):
    """Check reproducibility of anomaly detections."""
    async def _reproduce():
        from cosmos.anomaly.reproducibility import ReproducibilityChecker
        checker = ReproducibilityChecker()
        
        anomaly_ids = list(anomaly_id) if anomaly_id else None
        results = await checker.check_all(anomaly_ids)
        
        table = Table(title="Reproducibility Check")
        table.add_column("Test", style="cyan")
        table.add_column("Anomaly", style="white")
        table.add_column("Reproducible", style="green")
        table.add_column("Input Hash", style="white")
        table.add_column("Output Hash", style="white")
        
        for r in results:
            table.add_row(
                r.test_name,
                r.anomaly_id[:8] if r.anomaly_id else "N/A",
                "✓" if r.reproducible else "✗",
                r.input_hash[:16] + "...",
                r.output_hash[:16] + "...",
            )
        
        console.print(table)
        
        failed = [r for r in results if not r.reproducible]
        if failed:
            console.print(f"[red]{len(failed)} non-reproducible tests[/red]")
            for f in failed:
                console.print(f"  {f.test_name}: {f.diff_details}")
    
    asyncio.run(_reproduce())


@anomaly.group()
def anomaly():
    """Anomaly detection and analysis commands."""
    pass


if __name__ == "__main__":
    cli()