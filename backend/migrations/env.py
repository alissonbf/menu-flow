from alembic import context
from sqlalchemy import create_engine

from app.db import database_url
from app.models import Base, UtcDateTime

url = context.config.attributes.get("url") or database_url()


def render_item(kind, value, _):
    # A migração não depende do código do aplicativo.
    if kind == "type" and isinstance(value, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False


with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()
