"""Bring the database up to date when the API starts.

1. Create any missing tables (a brand-new database gets the whole current schema).
2. Apply Alembic migrations. Every migration is idempotent, so this is safe on a
   fresh database, on one created by older `create_all` code with no migration
   history (production, as of 2026-12), and on one that's already current.
3. Seed the shared catalog (foods, exercises, plans) where it's missing.

Running this on startup means no separate migration step is needed on hosts
that don't offer one (Render's free plan has no pre-deploy command).
"""
import logging
import os

from alembic import command
from alembic.config import Config

import catalog
import models
from database import SessionLocal, engine

log = logging.getLogger(__name__)
HERE = os.path.dirname(os.path.abspath(__file__))


def run_migrations() -> None:
    # Built in code rather than from alembic.ini, so Alembic doesn't reconfigure
    # (and silence) the server's logging.
    cfg = Config()
    cfg.set_main_option("script_location", os.path.join(HERE, "alembic"))
    command.upgrade(cfg, "head")


def bootstrap() -> None:
    models.Base.metadata.create_all(bind=engine)
    run_migrations()
    db = SessionLocal()
    try:
        added = catalog.seed(db)
    finally:
        db.close()
    if any(added.values()):
        log.warning("Seeded catalog: %s", added)
