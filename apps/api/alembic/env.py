from alembic import context
from app.core.config import get_settings
from app.db.session import engine_for
from app.db.models.business import Base
from app.domains.plan import models as plan_models  # register plan tables

if context.is_offline_mode():
    context.configure(url=get_settings().database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine_for(get_settings().database_url).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
