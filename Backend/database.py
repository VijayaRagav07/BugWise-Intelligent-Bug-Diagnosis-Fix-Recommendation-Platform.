import json
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "data" / "defects.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bug_submissions (
                bug_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                stack_trace TEXT,
                environment TEXT,
                component TEXT,
                status TEXT NOT NULL DEFAULT 'SUBMITTED',
                detected_exceptions_json TEXT NOT NULL DEFAULT '[]',
                attachments_json TEXT NOT NULL DEFAULT '[]',
                triage_json TEXT,
                log_analysis_json TEXT,
                orchestration_status TEXT,
                root_cause_json TEXT,
                fix_recommendation_json TEXT,
                m3_status TEXT,
                resolution_notes TEXT,
                confirmed_fix TEXT,
                kb_approved INTEGER NOT NULL DEFAULT 0,
                kb_indexed_at TEXT,
                content_hash TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(bug_submissions)").fetchall()
        }
        migrations = {
            "triage_json": "TEXT",
            "log_analysis_json": "TEXT",
            "orchestration_status": "TEXT",
            "root_cause_json": "TEXT",
            "fix_recommendation_json": "TEXT",
            "m3_status": "TEXT",
            "resolution_notes": "TEXT",
            "confirmed_fix": "TEXT",
            "kb_approved": "INTEGER NOT NULL DEFAULT 0",
            "kb_indexed_at": "TEXT",
            "content_hash": "TEXT",
        }
        for col, col_type in migrations.items():
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE bug_submissions ADD COLUMN {col} {col_type}")
        conn.commit()


def safe_json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback