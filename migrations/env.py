from logging.config import fileConfig
from alembic import context
from sqlalchemy import create_engine, pool
from app.config import get_settings
from app.db import Base, normalize_url
from app import models  # noqa: F401

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
s = get_settings()
url = normalize_url(s.migration_database_url or s.database_url)
target_metadata = Base.metadata

def offline():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={'paramstyle':'named'}, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()

def online():
    # Construct from the URL directly; % in passwords must not be fed through ConfigParser interpolation.
    args = {'prepare_threshold': None, 'connect_timeout': 15} if url.startswith('postgresql') else {}
    engine = create_engine(url, poolclass=pool.NullPool, connect_args=args)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()

if context.is_offline_mode():
    offline()
else:
    online()
