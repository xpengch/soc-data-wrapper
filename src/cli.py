"""Command Line Interface

Provides CLI commands for processing SoC documents.
"""

import os
import sys
import click
import yaml
from pathlib import Path
from typing import Optional

from src.main import ProcessingPipeline, process_files


def load_config(config_path: str) -> dict:
    """Load configuration from YAML file"""
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return config


@click.group()
@click.option('--config', '-c', default='config/config.yaml', help='Configuration file path')
@click.option('--dry-run', is_flag=True, help='Enable dry-run mode (no database writes)')
@click.pass_context
def cli(ctx, config, dry_run):
    """SoC Chip Data Cleaning Tool

    Process SoC documentation and extract entities for knowledge base.
    """
    ctx.ensure_object(dict)

    # Load configuration
    config_path = Path(config)
    if not config_path.exists():
        click.echo(f"Configuration file not found: {config}", err=True)
        sys.exit(1)

    ctx.obj['config'] = load_config(config)
    ctx.obj['config_path'] = str(config_path)

    # Override dry-run if specified
    if dry_run:
        ctx.obj['config']['etl']['dry_run'] = True

    # Check for environment variable overrides
    _apply_env_overrides(ctx.obj['config'])


def _apply_env_overrides(config: dict):
    """Apply environment variable overrides to config"""
    env_mapping = {
        'POSTGRES_HOST': ('database', 'postgres', 'host'),
        'POSTGRES_PORT': ('database', 'postgres', 'port'),
        'POSTGRES_DB': ('database', 'postgres', 'database'),
        'POSTGRES_USER': ('database', 'postgres', 'user'),
        'POSTGRES_PASSWORD': ('database', 'postgres', 'password'),
        'NEO4J_URI': ('database', 'neo4j', 'uri'),
        'NEO4J_USER': ('database', 'neo4j', 'user'),
        'NEO4J_PASSWORD': ('database', 'neo4j', 'password'),
        'DRY_RUN': ('etl', 'dry_run'),
    }

    for env_var, config_path in env_mapping.items():
        value = os.environ.get(env_var)
        if value is not None:
            # Navigate to config location
            target = config
            for key in config_path[:-1]:
                if key not in target:
                    target[key] = {}
                target = target[key]

            # Convert value type
            final_key = config_path[-1]
            if env_var == 'DRY_RUN':
                target[final_key] = value.lower() in ('true', '1', 'yes')
            elif env_var == 'POSTGRES_PORT':
                target[final_key] = int(value)
            else:
                target[final_key] = value


@cli.command()
@click.argument('path', type=click.Path(exists=True))
@click.option('--recursive', '-r', is_flag=True, default=True, help='Process directories recursively')
@click.option('--pattern', '-p', default="**/*.{docx,pptx,md,txt}", help='File pattern to match')
@click.pass_context
def process(ctx, path, recursive, pattern):
    """Process a document or directory.

    Examples:
        python -m src.cli process document.docx
        python -m src.cli process ./docs/ --pattern "*.docx"
    """
    config = ctx.obj['config']

    click.echo(f"SoC Data Cleaning Tool")
    click.echo(f"Mode: {'DRY RUN' if config['etl']['dry_run'] else 'LIVE'}")
    click.echo(f"Processing: {path}")
    click.echo()

    # Process files
    results = process_files([path], config)

    # Show results
    if results:
        click.echo("\n=== Results ===")
        for result in results:
            status = click.style("✓", fg='green') if result.success else click.style("✗", fg='red')
            click.echo(f"{status} {result.source}: {result.chunks_count} chunks, "
                      f"{result.entities_count} entities, {result.relations_count} relations")
            if result.errors:
                for error in result.errors:
                    click.echo(f"  ERROR: {error}", err=True)


@cli.command()
@click.pass_context
def status(ctx):
    """Show database status and statistics."""
    config = ctx.obj['config']

    pipeline = ProcessingPipeline(config)

    try:
        # Test connections
        click.echo("Testing database connections...")
        connections = pipeline.storage.test_connections()

        click.echo(f"  PostgreSQL: {'✓ Connected' if connections['postgres'] else '✗ Failed'}")
        click.echo(f"  Neo4j:      {'✓ Connected' if connections['neo4j'] else '✗ Failed'}")

        # Get statistics
        click.echo("\nDatabase Statistics:")

        stats = pipeline.get_stats()

        pg_stats = stats.get('postgres', {})
        if pg_stats:
            click.echo(f"\n  PostgreSQL:")
            click.echo(f"    Total chunks:     {pg_stats.get('total_chunks', 0):,}")
            click.echo(f"    Total sources:    {pg_stats.get('total_sources', 0):,}")
            click.echo(f"    Register chunks:  {pg_stats.get('register_chunks', 0):,}")
            click.echo(f"    Table chunks:     {pg_stats.get('table_chunks', 0):,}")
            click.echo(f"    Code chunks:      {pg_stats.get('code_chunks', 0):,}")
            click.echo(f"    Text chunks:      {pg_stats.get('text_chunks', 0):,}")
            click.echo(f"    With entities:    {pg_stats.get('chunks_with_entities', 0):,}")
            click.echo(f"    Last updated:     {pg_stats.get('last_updated', 'Never')}")

        neo4j_stats = stats.get('neo4j', {})
        if neo4j_stats:
            click.echo(f"\n  Neo4j:")
            click.echo(f"    IP Cores:         {neo4j_stats.get('ipcore_count', 0):,}")
            click.echo(f"    Registers:        {neo4j_stats.get('register_count', 0):,}")
            click.echo(f"    Buses:            {neo4j_stats.get('bus_count', 0):,}")
            click.echo(f"    Interrupts:       {neo4j_stats.get('interrupt_count', 0):,}")
            click.echo(f"    Clock Domains:    {neo4j_stats.get('clockdomain_count', 0):,}")
            click.echo(f"    Power Domains:    {neo4j_stats.get('powerdomain_count', 0):,}")

    finally:
        pipeline.close()


@cli.command()
@click.option('--yes', '-y', is_flag=True, help='Skip confirmation')
@click.pass_context
def truncate(ctx, yes):
    """Delete all data from databases (USE WITH CAUTION!)."""
    config = ctx.obj['config']

    if not yes:
        if not click.confirm("This will delete ALL data from both databases. Continue?"):
            click.echo("Aborted.")
            return

        if not click.confirm("Are you REALLY sure? This cannot be undone!"):
            click.echo("Aborted.")
            return

    pipeline = ProcessingPipeline(config)

    try:
        click.echo("Truncating databases...")
        results = pipeline.storage.truncate_all()

        click.echo(f"  Deleted {results.get('postgres_chunks', 0)} chunks from PostgreSQL")
        click.echo(f"  Deleted {results.get('neo4j_nodes', 0)} nodes from Neo4j")

    finally:
        pipeline.close()


@cli.command()
@click.argument('path', type=click.Path(exists=True))
@click.pass_context
def parse(ctx, path):
    """Parse a document and show the structure (for debugging)."""
    config = ctx.obj['config']

    from src.parsers import ParserFactory

    factory = ParserFactory(config.get('parsing', {}))

    click.echo(f"Parsing: {path}")

    try:
        document = factory.parse(path)

        click.echo(f"\nDocument Type: {document.doc_type}")
        click.echo(f"Sections: {len(document.sections)}")
        click.echo(f"Content Length: {len(document.content)} characters")

        click.echo("\nSections:")
        for i, section in enumerate(document.sections, 1):
            click.echo(f"  {i}. Level {section.level}: {section.title or '(untitled)'}")
            click.echo(f"     Content: {len(section.content)} chars")

            if section.is_table:
                click.echo(f"     [TABLE]")
            if section.is_code_block:
                click.echo(f"     [CODE]")
            if section.is_register_block:
                click.echo(f"     [REGISTER]")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)


@cli.command()
@click.argument('path', type=click.Path(exists=True))
@click.option('--limit', '-l', default=10, help='Limit number of entities to show')
@click.pass_context
def extract(ctx, path, limit):
    """Extract entities from a document (for debugging)."""
    config = ctx.obj['config']

    from src.parsers import ParserFactory
    from src.processors.cleaner import TextCleaner
    from src.processors.chunker import SmartChunker
    from src.processors.entity_extractor import EntityExtractor

    click.echo(f"Extracting entities from: {path}")

    try:
        # Parse
        factory = ParserFactory(config.get('parsing', {}))
        document = factory.parse(path)

        # Clean
        cleaner = TextCleaner(config.get('processing', {}).get('cleaning', {}))
        document = cleaner.clean(document)

        # Chunk
        chunker = SmartChunker(config.get('processing', {}).get('chunking', {}))
        chunks = chunker.chunk(document)

        # Extract
        extractor = EntityExtractor(config.get('entity_extraction', {}))
        entities, relations = extractor.extract(chunks)

        click.echo(f"\nFound {len(entities)} entities:")

        # Group by type
        by_type = {}
        for entity in entities:
            et = entity.entity_type.value
            if et not in by_type:
                by_type[et] = []
            by_type[et].append(entity)

        for entity_type, type_entities in sorted(by_type.items()):
            click.echo(f"\n  {entity_type.upper()} ({len(type_entities)}):")
            for entity in type_entities[:limit]:
                attrs = ", ".join(f"{k}={v}" for k, v in entity.attributes.items() if v)
                click.echo(f"    - {entity.name}" + (f" ({attrs})" if attrs else ""))

        click.echo(f"\nFound {len(relations)} relations:")
        for i, rel in enumerate(relations[:limit]):
            click.echo(f"  {i+1}. {rel.source} -[{rel.relation_type.value}]-> {rel.target}")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        import traceback
        traceback.print_exc()


@cli.command()
def config_show():
    """Show current configuration."""
    config_path = Path('config/config.yaml')

    if not config_path.exists():
        click.echo("Configuration file not found.", err=True)
        return

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    click.echo("Current Configuration:")
    click.echo(yaml.dump(config, default_flow_style=False, sort_keys=False))


@cli.command()
@click.option('--host', '-h', default='localhost', help='PostgreSQL host')
@click.option('--port', '-p', default=5432, type=int, help='PostgreSQL port')
@click.option('--database', '-d', default='soc_knowledge', help='PostgreSQL database name')
@click.option('--user', '-u', default='soc_writer', help='PostgreSQL user')
@click.option('--password', '-w', required=True, help='PostgreSQL password')
def init_pg(host, port, database, user, password):
    """Initialize PostgreSQL database with pgvector extension.

    This command helps you set up a new PostgreSQL database with pgvector.
    """
    import psycopg2

    click.echo("Initializing PostgreSQL database...")

    # Connect to postgres database to create new database
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            database='postgres',
            user=user,
            password=password
        )
        conn.autocommit = True
        cur = conn.cursor()

        # Create database
        cur.execute(f"SELECT 1 FROM pg_database WHERE datname = '{database}'")
        if cur.fetchone():
            click.echo(f"  Database '{database}' already exists")
        else:
            cur.execute(f"CREATE DATABASE {database}")
            click.echo(f"  Created database '{database}'")

        cur.close()
        conn.close()

    except Exception as e:
        click.echo(f"  Error: {e}", err=True)
        return

    # Connect to new database and create extension
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            database=database,
            user=user,
            password=password
        )
        conn.autocommit = True
        cur = conn.cursor()

        # Create pgvector extension
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        click.echo("  Created pgvector extension")

        # Read and execute schema
        schema_path = Path('shared/schemas/postgres.sql')
        if schema_path.exists():
            with open(schema_path, 'r') as f:
                schema_sql = f.read()

            cur.execute(schema_sql)
            click.echo("  Created tables and indexes")
        else:
            click.echo("  Schema file not found, skipping table creation")

        cur.close()
        conn.close()

        click.echo(f"\n✓ PostgreSQL database initialized successfully!")
        click.echo(f"\nConnection details:")
        click.echo(f"  Host: {host}")
        click.echo(f"  Port: {port}")
        click.echo(f"  Database: {database}")
        click.echo(f"  User: {user}")

    except Exception as e:
        click.echo(f"  Error: {e}", err=True)


def main():
    """Entry point for CLI"""
    cli(obj={})


if __name__ == '__main__':
    main()
