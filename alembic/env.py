"""Run PostgreSQL migrations from the same configuration as the API."""

from alembic import context
from app.core.config import Settings
from app.db.session import Database
from app.models import Base

settings = Settings()
if context.is_offline_mode():
    context.configure(
        url=settings.database_url.get_secret_value(),
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    db = Database(settings.database_url.get_secret_value())
    with db.engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    db.engine.dispose()
