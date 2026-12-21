"""Where the databases package writes its DDL."""

from __future__ import annotations

from pathlib import Path

DATABASES = Path(__file__).resolve().parents[2]
POSTGRES_DDL = DATABASES / "output" / "postgres"
"""The Postgres DDL of each type, `cpt.sql`; each database has its own folder."""
SQLITE_DDL = DATABASES / "output" / "sqlite"
