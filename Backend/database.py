import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "defects.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    existing = {
        row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bug_submissions (
                bug_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                stack_trace TEXT DEFAULT '',
                environment TEXT DEFAULT 'Unknown',
                component TEXT DEFAULT 'General',
                uploaded_files TEXT DEFAULT '[]',
                detected_exceptions TEXT DEFAULT '[]',
                status TEXT DEFAULT 'SUBMITTED',
                created_at TEXT NOT NULL,
                triage_json TEXT,
                log_analysis_json TEXT,
                orchestration_status TEXT,
                agent_errors_json TEXT DEFAULT '[]',
                root_cause_json TEXT,
                fix_recommendation_json TEXT,
                m3_status TEXT
            )
            """
        )
        _ensure_column(conn, "bug_submissions", "triage_json", "TEXT")
        _ensure_column(conn, "bug_submissions", "log_analysis_json", "TEXT")
        _ensure_column(conn, "bug_submissions", "orchestration_status", "TEXT")
        _ensure_column(conn, "bug_submissions", "agent_errors_json", "TEXT DEFAULT '[]'")
        _ensure_column(conn, "bug_submissions", "root_cause_json", "TEXT")
        _ensure_column(conn, "bug_submissions", "fix_recommendation_json", "TEXT")
        _ensure_column(conn, "bug_submissions", "m3_status", "TEXT")
        conn.commit()