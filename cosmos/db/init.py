"""Database initialization CLI for COSMOS INTELLIGENCE."""

import asyncio
import click
from rich.console import Console

from cosmos.db.session import init_db, close_db
from cosmos.logging import setup_logging

console = Console()


@click.group()
@click.option("--log-level", default="INFO", help="Log level")
def db_cli(log_level: str):
    """Database initialization commands."""
    setup_logging(log_level)


@db_cli.command()
def init():
    """Create all tables, schemas, and extensions."""
    async def _init():
        await init_db()
        console.print("[green]Database initialized successfully[/green]")
    
    asyncio.run(_init())


@db_cli.command()
def create_schemas():
    """Create database schemas only."""
    from cosmos.config import settings
    from cosmos.db.session import get_async_engine
    from sqlalchemy import text
    
    async def _create():
        engine = get_async_engine()
        async with engine.begin() as conn:
            for schema in ["ingestion", "literature", "anomaly", "hypothesis"]:
                await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
                console.print(f"[green]Schema created: {schema}[/green]")
            
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            console.print("[green]pgvector extension created[/green]")
    
    asyncio.run(_create())


@db_cli.command()
def drop_all():
    """Drop all tables (use with caution!)."""
    if not click.confirm("This will drop ALL tables. Are you sure?"):
        return
    
    from cosmos.db.session import get_async_engine
    from cosmos.db.models import Base
    
    async def _drop():
        engine = get_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            console.print("[yellow]All tables dropped[/yellow]")
    
    asyncio.run(_drop())


@db_cli.command()
def check():
    """Verify database connectivity and schema."""
    from cosmos.config import settings
    from cosmos.db.session import get_async_engine
    from sqlalchemy import text
    
    async def _check():
        engine = get_async_engine()
        async with engine.begin() as conn:
            # Check connection
            result = await conn.execute(text("SELECT 1"))
            assert result.scalar() == 1
            console.print("[green]Database connection: OK[/green]")
            
            # Check pgvector
            result = await conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
            pgvector = result.scalar()
            if pgvector:
                console.print("[green]pgvector extension: OK[/green]")
            else:
                console.print("[red]pgvector extension: MISSING[/red]")
            
            # Check schemas
            result = await conn.execute(text("""
                SELECT schema_name FROM information_schema.schemata 
                WHERE schema_name IN ('public', 'ingestion', 'literature', 'anomaly', 'hypothesis')
                ORDER BY schema_name
            """))
            schemas = [row[0] for row in result.fetchall()]
            console.print(f"[green]Schemas found: {', '.join(schemas)}[/green]")
            
            # Check tables
            for schema in schemas:
                result = await conn.execute(text(f"""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = '{schema}' ORDER BY table_name
                """))
                tables = [row[0] for row in result.fetchall()]
                console.print(f"  {schema}: {len(tables)} tables - {', '.join(tables)}")
    
    asyncio.run(_check())


if __name__ == "__main__":
    db_cli()