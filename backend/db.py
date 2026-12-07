"""SQLite database helpers for users and download history."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from backend.config import settings


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with db_session(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                media_type TEXT NOT NULL,
                quality TEXT NOT NULL,
                file_ext TEXT NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_downloads_user_created ON downloads(username, created_at DESC);"
        )


def get_user(username: str, db_path: Path | None = None) -> dict | None:
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash, is_admin, created_at FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row else None


def list_users(db_path: Path | None = None) -> list[dict]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT id, username, is_admin, created_at FROM users ORDER BY username ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def count_users(db_path: Path | None = None) -> int:
    with db_session(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        return int(row["cnt"])


def create_user(
    username: str, password_hash: str, is_admin: bool = False, db_path: Path | None = None
) -> dict:
    created_at = _utc_now_iso()
    with db_session(db_path) as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?)",
            (username, password_hash, 1 if is_admin else 0, created_at),
        )
    return {
        "username": username,
        "is_admin": 1 if is_admin else 0,
        "created_at": created_at,
    }


def upsert_user_password(
    username: str, password_hash: str, is_admin: bool | None = None, db_path: Path | None = None
) -> None:
    existing = get_user(username, db_path)
    if not existing:
        create_user(username, password_hash, is_admin=bool(is_admin), db_path=db_path)
        return
    with db_session(db_path) as conn:
        if is_admin is None:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = ?",
                (password_hash, username),
            )
        else:
            conn.execute(
                "UPDATE users SET password_hash = ?, is_admin = ? WHERE username = ?",
                (password_hash, 1 if is_admin else 0, username),
            )


def delete_user(username: str, db_path: Path | None = None) -> bool:
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM users WHERE username = ?", (username,))
        return cur.rowcount > 0


def record_download(
    job_id: str,
    username: str,
    url: str,
    title: str,
    media_type: str,
    quality: str,
    file_ext: str,
    status: str = "queued",
    error: str | None = None,
    db_path: Path | None = None,
) -> None:
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO downloads (job_id, username, url, title, media_type, quality, file_ext, status, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                title = excluded.title,
                quality = excluded.quality,
                file_ext = excluded.file_ext,
                status = excluded.status,
                error = excluded.error
            """,
            (job_id, username, url, title, media_type, quality, file_ext, status, error, _utc_now_iso()),
        )


def update_download_status(
    job_id: str,
    status: str,
    title: str | None = None,
    quality: str | None = None,
    file_ext: str | None = None,
    error: str | None = None,
    db_path: Path | None = None,
) -> None:
    fields: list[str] = ["status = ?"]
    params: list[object] = [status]
    if title is not None:
        fields.append("title = ?")
        params.append(title)
    if quality is not None:
        fields.append("quality = ?")
        params.append(quality)
    if file_ext is not None:
        fields.append("file_ext = ?")
        params.append(file_ext)
    if error is not None:
        fields.append("error = ?")
        params.append(error)
    params.append(job_id)

    with db_session(db_path) as conn:
        conn.execute(f"UPDATE downloads SET {', '.join(fields)} WHERE job_id = ?", params)


def get_user_history(username: str, limit: int = 20, db_path: Path | None = None) -> list[dict]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT job_id, url, title, media_type, quality, file_ext, status, error, created_at
            FROM downloads
            WHERE username = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (username, limit),
        ).fetchall()
        return [dict(r) for r in rows]
