"""
app/storage/db.py
-----------------
Lightweight SQLite persistence layer with WAL mode and parameterized queries.
Provides a clean repository interface so a future PostgreSQL migration only
requires replacing this module's connection/DDL adapter.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sqlite3
import threading

from app.api.schemas import DataQualityReport

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scan_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    market TEXT NOT NULL,
    provider TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    status TEXT NOT NULL,
    total_requested INTEGER NOT NULL,
    successfully_validated INTEGER NOT NULL,
    failed_count INTEGER NOT NULL,
    missing_fundamentals_count INTEGER NOT NULL,
    stale_count INTEGER NOT NULL,
    rejected_count INTEGER NOT NULL,
    duration_seconds REAL NOT NULL,
    freshness_status TEXT NOT NULL,
    universe_source TEXT NOT NULL,
    universe_degraded INTEGER NOT NULL DEFAULT 0,
    report_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_scan_runs_market_completed
    ON scan_runs (market, completed_at DESC);
"""


class Database:
    """Thread-safe SQLite database wrapper for scan observability and future state."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def init_db(self) -> None:
        """Create tables and record schema version 1 if needed."""
        with self._lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
                (1,),
            )
            conn.commit()

    def record_scan_run(
        self,
        *,
        started_at: str,
        completed_at: str,
        status: str,
        report: DataQualityReport,
    ) -> int:
        """Persist a completed or failed scan's DataQualityReport."""
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO scan_runs (
                    market, provider, started_at, completed_at, status,
                    total_requested, successfully_validated, failed_count,
                    missing_fundamentals_count, stale_count, rejected_count,
                    duration_seconds, freshness_status, universe_source,
                    universe_degraded, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.market,
                    report.provider,
                    started_at,
                    completed_at,
                    status,
                    report.total_requested,
                    report.successfully_validated,
                    len(report.failed_symbols),
                    len(report.missing_fundamentals),
                    len(report.stale_symbols),
                    len(report.rejected_symbols),
                    report.duration_seconds,
                    report.freshness_status,
                    report.universe_source,
                    1 if report.universe_degraded else 0,
                    report.model_dump_json(),
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def get_latest_scan_run(self, market: str) -> DataQualityReport | None:
        """Return the most recent persisted DataQualityReport for a market."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT report_json FROM scan_runs
                WHERE market = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (market.upper(),),
            ).fetchone()
            if not row:
                return None
            return DataQualityReport.model_validate(json.loads(row["report_json"]))

    def get_recent_scan_runs(self, limit: int = 10) -> list[dict]:
        """Return recent scan run summaries."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, market, provider, started_at, completed_at, status,
                       total_requested, successfully_validated, failed_count,
                       missing_fundamentals_count, stale_count, rejected_count,
                       duration_seconds, freshness_status, universe_source,
                       universe_degraded
                FROM scan_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
