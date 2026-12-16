from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class SessionRecord:
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0


@dataclass(slots=True)
class MessageRecord:
    id: str
    session_id: str
    role: str
    content: str
    created_at: str


@dataclass(slots=True)
class RunRecord:
    id: str
    session_id: str
    question: str
    status: str
    answer: str
    created_at: str
    finished_at: str | None


@dataclass(slots=True)
class ToolEventRecord:
    id: str
    run_id: str
    sequence: int
    tool_name: str
    arguments: dict[str, Any]
    result: str
    status: str
    duration_ms: int
    created_at: str


class AuditRepository:
    """SQLite persistence for sessions, messages, runs and tool traces."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL,
                    answer TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS tool_events (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments TEXT NOT NULL,
                    result TEXT NOT NULL,
                    status TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE INDEX IF NOT EXISTS idx_runs_session ON runs(session_id);
                CREATE INDEX IF NOT EXISTS idx_events_run ON tool_events(run_id);
                """
            )

    def create_session(self, title: str = "新分析") -> SessionRecord:
        session_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO sessions(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, title[:80] or "新分析", now, now),
            )
        return SessionRecord(session_id, title[:80] or "新分析", now, now, 0)

    def get_session(self, session_id: str) -> SessionRecord | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT s.id, s.title, s.created_at, s.updated_at, COUNT(m.id) AS message_count
                FROM sessions s LEFT JOIN messages m ON m.session_id = s.id
                WHERE s.id = ? GROUP BY s.id
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return SessionRecord(
            row["id"], row["title"], row["created_at"], row["updated_at"], row["message_count"]
        )

    def list_sessions(self) -> list[SessionRecord]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT s.id, s.title, s.created_at, s.updated_at, COUNT(m.id) AS message_count
                FROM sessions s LEFT JOIN messages m ON m.session_id = s.id
                GROUP BY s.id ORDER BY s.updated_at DESC
                """
            ).fetchall()
        return [
            SessionRecord(
                row["id"], row["title"], row["created_at"], row["updated_at"], row["message_count"]
            )
            for row in rows
        ]

    def delete_session(self, session_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            deleted = cursor.rowcount > 0
        return deleted

    def add_message(self, session_id: str, role: str, content: str) -> MessageRecord:
        message_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO messages(id, session_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (message_id, session_id, role, content, now),
            )
            connection.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        return MessageRecord(message_id, session_id, role, content, now)

    def list_messages(self, session_id: str, limit: int = 50) -> list[MessageRecord]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM (
                    SELECT id, session_id, role, content, created_at
                    FROM messages WHERE session_id = ?
                    ORDER BY created_at DESC LIMIT ?
                ) ORDER BY created_at ASC
                """,
                (session_id, limit),
            ).fetchall()
        return [
            MessageRecord(row["id"], row["session_id"], row["role"], row["content"], row["created_at"])
            for row in rows
        ]

    def create_run(self, session_id: str, question: str) -> RunRecord:
        run_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO runs(id, session_id, question, status, answer, created_at) VALUES (?, ?, ?, 'running', '', ?)",
                (run_id, session_id, question, now),
            )
        return RunRecord(run_id, session_id, question, "running", "", now, None)

    def finish_run(self, run_id: str, answer: str, status: str = "completed") -> None:
        with self.connect() as connection:
            connection.execute(
                "UPDATE runs SET answer = ?, status = ?, finished_at = ? WHERE id = ?",
                (answer, status, utc_now(), run_id),
            )

    def add_tool_event(
        self,
        run_id: str,
        sequence: int,
        tool_name: str,
        arguments: dict[str, Any],
        result: str,
        status: str,
        duration_ms: int,
    ) -> ToolEventRecord:
        event_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO tool_events(
                    id, run_id, sequence, tool_name, arguments, result, status, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    run_id,
                    sequence,
                    tool_name,
                    json.dumps(arguments, ensure_ascii=False, default=str),
                    result,
                    status,
                    duration_ms,
                    now,
                ),
            )
        return ToolEventRecord(
            event_id, run_id, sequence, tool_name, arguments, result, status, duration_ms, now
        )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            events = connection.execute(
                "SELECT * FROM tool_events WHERE run_id = ? ORDER BY sequence ASC", (run_id,)
            ).fetchall()
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "question": row["question"],
            "status": row["status"],
            "answer": row["answer"],
            "created_at": row["created_at"],
            "finished_at": row["finished_at"],
            "events": [
                {
                    "id": event["id"],
                    "sequence": event["sequence"],
                    "tool_name": event["tool_name"],
                    "arguments": json.loads(event["arguments"]),
                    "result": event["result"],
                    "status": event["status"],
                    "duration_ms": event["duration_ms"],
                    "created_at": event["created_at"],
                }
                for event in events
            ],
        }
