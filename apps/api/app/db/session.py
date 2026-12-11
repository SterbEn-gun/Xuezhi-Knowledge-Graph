from functools import lru_cache
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.core.config import get_settings

@lru_cache
def engine_for(url):
    kwargs = {'pool_pre_ping': True}
    if url.startswith('sqlite'):
        kwargs['connect_args'] = {'check_same_thread': False}
    elif url.startswith('postgresql'):
        kwargs['connect_args'] = {'connect_timeout': 5, 'options': '-c statement_timeout=10000'}
    engine = create_engine(url, **kwargs)
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def enable_foreign_keys(connection, record):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine

def get_db():
    with Session(engine_for(get_settings().database_url), expire_on_commit=False) as db:
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
