import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from ..errors import StorageError
from ..utils.timeutil import iso, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS places (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    latitude   REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude  REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    place_id     TEXT NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    observed_at  TEXT NOT NULL,
    source       TEXT NOT NULL CHECK (source IN ('model', 'station')),
    pm2_5        REAL,
    pm10         REAL,
    us_aqi       INTEGER,
    eu_aqi       INTEGER,
    in_aqi       INTEGER,
    station_name TEXT,
    distance_km  REAL,
    PRIMARY KEY (place_id, source, observed_at)
);
"""
SNAPSHOT_FIELDS = ("place_id", "observed_at", "source", "pm2_5", "pm10",
                   "us_aqi", "eu_aqi", "in_aqi", "station_name", "distance_km")


class SQLiteStorage:
    name = "sqlite"

    def __init__(self, path: str, retention_days: int = 90):
        self.path, self.retention_days = path, retention_days
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"Cannot create database folder: {exc.strerror}") from None
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        try:
            db = sqlite3.connect(self.path, timeout=5)
            try:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                with db:  # commit or roll back
                    yield db
            finally:
                db.close()
        except sqlite3.Error as exc:
            raise StorageError("The local database is unavailable.") from exc

    def list_places(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM places ORDER BY created_at, id").fetchall()
        return [dict(row) for row in rows]

    def add_place(self, place: dict) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO places (id, name, latitude, longitude, created_at) "
                "VALUES (:id, :name, :latitude, :longitude, :created_at) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name",
                place,
            )

    def delete_place(self, place_id: str) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM places WHERE id = ?", (place_id,)).rowcount > 0

    def save_snapshot(self, snapshot: dict) -> None:
        values = [snapshot.get(field) for field in SNAPSHOT_FIELDS]
        cutoff = iso(utc_now() - timedelta(days=self.retention_days))
        with self._connect() as db:
            db.execute(
                f"INSERT OR REPLACE INTO snapshots ({', '.join(SNAPSHOT_FIELDS)}) "
                f"VALUES ({', '.join('?' * len(SNAPSHOT_FIELDS))})",
                values,
            )
            db.execute("DELETE FROM snapshots WHERE observed_at < ?", (cutoff,))

    def list_snapshots(self, place_id: str, since: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM snapshots WHERE place_id = ? AND observed_at >= ? ORDER BY observed_at, source",
                (place_id, since),
            ).fetchall()
        return [dict(row) for row in rows]
