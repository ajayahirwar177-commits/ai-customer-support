"""
Alembic environment configuration for async SQLAlchemy.

This file tells Alembic how to connect to the database and which
models to watch for schema changes. It uses async engine to match
our application's async SQLAlchemy setup.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Import our SQLAlchemy Base so Alembic can detect model changes
from app.core.database import Base
from app.core.config import get_settings

# Import ALL models here so they are registered with Base.metadata
# This is critical — if a model isn't imported, Alembic won't see it
from app.models.user import User  # noqa: F401
from app.models.document import Document, DocumentChunk  # noqa: F401
from app.models.conversation import Conversation, Message  # noqa: F401
from app.models.feedback import Feedback  # noqa: F401

# Alembic Config object — provides access to .ini file values
config = context.config

# Set the sqlalchemy.url from our settings (overrides alembic.ini)
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

# Set up logging from the config file
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for autogenerate support
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode — generates SQL without connecting."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations using the provided connection."""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode with async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Entry point for online migrations — delegates to async runner."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
