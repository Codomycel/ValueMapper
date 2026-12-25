"""Controller metadata: pause flag, schema version."""
import sqlite3


def is_paused(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM controller_meta WHERE key='paused'").fetchone()
    return row is not None and row["value"] == "true"


def set_paused(conn: sqlite3.Connection, paused: bool) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO controller_meta (key, value) VALUES ('paused', ?)",
        ("true" if paused else "false",),
    )
    conn.commit()


def get_schema_version(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM controller_meta WHERE key='schema_version'").fetchone()
    return row["value"] if row else "0"
