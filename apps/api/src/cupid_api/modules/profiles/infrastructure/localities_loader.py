"""Loads `data/localities_es.csv` into `localities` (idempotent upsert).

Used by migration 0003 and by the CLI (`python -m cupid_api.modules.profiles.cli localities-sync`).
Synchronous on purpose: Alembic runs migrations through `connection.run_sync`.
"""

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from cupid_api.modules.profiles.domain.localities import normalize_search

CSV_PATH = Path(__file__).resolve().parent / "data" / "localities_es.csv"
_BATCH = 1000

_UPSERT = sa.text(
    """
    INSERT INTO localities
        (id, name, province, province_code, country, population, search_name, location)
    VALUES
        (:id, :name, :province, :province_code, 'ES', :population, :search_name,
         ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)
    ON CONFLICT (id) DO UPDATE SET
        name = EXCLUDED.name,
        province = EXCLUDED.province,
        province_code = EXCLUDED.province_code,
        population = EXCLUDED.population,
        search_name = EXCLUDED.search_name,
        location = EXCLUDED.location
    """
)


def read_localities(path: Path = CSV_PATH) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            yield {
                "id": row["id"],
                "name": row["name"],
                "province": row["province"],
                "province_code": row["province_code"],
                "population": int(row["population"]),
                "search_name": normalize_search(row["name"]),
                "lat": float(row["latitude"]),
                "lon": float(row["longitude"]),
            }


def sync_localities(connection: Connection, path: Path = CSV_PATH) -> int:
    """Upsert every row of the CSV; returns the number of municipalities processed."""
    total = 0
    batch: list[dict[str, Any]] = []
    for row in read_localities(path):
        batch.append(row)
        if len(batch) >= _BATCH:
            connection.execute(_UPSERT, batch)
            total += len(batch)
            batch = []
    if batch:
        connection.execute(_UPSERT, batch)
        total += len(batch)
    return total
