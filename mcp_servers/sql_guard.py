from __future__ import annotations

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class SQLGuardError(ValueError):
    """Raised when SQL violates the read-only policy."""


_BLOCKED_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|replace|reindex|analyze)\b",
    re.IGNORECASE,
)
_COMMENT_PATTERN = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_SINGLE_QUOTED = re.compile(r"'(?:''|[^'])*'")


def _mask_literals_and_comments(sql: str) -> str:
    masked = _COMMENT_PATTERN.sub(" ", sql)
    return _SINGLE_QUOTED.sub("''", masked)


def validate_readonly_sql(sql: str, max_rows: int = 200) -> str:
    """Validate the shape of a read-only SQLite statement.

    Execution is additionally protected by PRAGMA query_only, an SQLite
    authorizer and a progress handler. Validation is a first line of defense,
    not the only safety mechanism.
    """

    sql = sql.strip()
    if not sql:
        raise SQLGuardError("SQL 不能为空")
    if len(sql) > 20_000:
        raise SQLGuardError("SQL 过长")

    normalized = sql.rstrip().rstrip(";").strip()
    masked = _mask_literals_and_comments(normalized)
    if ";" in masked:
        raise SQLGuardError("只允许执行单条 SQL")
    if not re.match(r"^(select|with)\b", masked, flags=re.IGNORECASE):
        raise SQLGuardError("只允许 SELECT 或 WITH 查询")
    match = _BLOCKED_KEYWORDS.search(masked)
    if match:
        raise SQLGuardError(f"禁止使用 {match.group(1).upper()} 等写操作")
    if max_rows < 1 or max_rows > 500:
        raise SQLGuardError("max_rows 必须在 1 到 500 之间")
    return normalized


@contextmanager
def readonly_connection(db_path: str | Path, timeout_seconds: int = 5) -> Iterator[sqlite3.Connection]:
    path = Path(db_path).resolve()
    if not path.exists():
        raise SQLGuardError(f"数据库不存在：{path}")

    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    deadline = time.monotonic() + max(1, timeout_seconds)
    connection.set_progress_handler(
        lambda: 1 if time.monotonic() > deadline else 0,
        10_000,
    )

    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    for optional_action in ("SQLITE_RECURSIVE", "SQLITE_PRAGMA"):
        action = getattr(sqlite3, optional_action, None)
        if action is not None:
            allowed_actions.add(action)

    def authorizer(action: int, *_args: Any) -> int:
        return sqlite3.SQLITE_OK if action in allowed_actions else sqlite3.SQLITE_DENY

    connection.set_authorizer(authorizer)
    try:
        yield connection
    finally:
        connection.close()


def quote_identifier(identifier: str) -> str:
    if not identifier or "\x00" in identifier:
        raise SQLGuardError("非法标识符")
    return '"' + identifier.replace('"', '""') + '"'


def list_table_names(db_path: str | Path) -> list[str]:
    with readonly_connection(db_path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    return [row["name"] for row in rows]


def describe_table(db_path: str | Path, table_name: str) -> list[dict[str, Any]]:
    if table_name not in list_table_names(db_path):
        raise SQLGuardError(f"表不存在：{table_name}")
    safe_table = quote_identifier(table_name)
    with readonly_connection(db_path) as connection:
        columns = connection.execute(f"PRAGMA table_info({safe_table})").fetchall()
    return [
        {
            "name": column["name"],
            "type": column["type"],
            "not_null": bool(column["notnull"]),
            "primary_key": bool(column["pk"]),
            "default": column["dflt_value"],
        }
        for column in columns
    ]


def execute_readonly_query(
    db_path: str | Path,
    sql: str,
    max_rows: int = 200,
    timeout_seconds: int = 5,
) -> dict[str, Any]:
    statement = validate_readonly_sql(sql, max_rows=max_rows)
    with readonly_connection(db_path, timeout_seconds=timeout_seconds) as connection:
        cursor = connection.execute(statement)
        rows = cursor.fetchmany(max_rows + 1)
        columns = [description[0] for description in cursor.description or []]
    truncated = len(rows) > max_rows
    rows = rows[:max_rows]
    return {
        "columns": columns,
        "rows": [dict(row) for row in rows],
        "row_count": len(rows),
        "truncated": truncated,
        "limit": max_rows,
    }


def profile_column(
    db_path: str | Path,
    table_name: str,
    column_name: str,
) -> dict[str, Any]:
    schema = describe_table(db_path, table_name)
    column = next((item for item in schema if item["name"] == column_name), None)
    if column is None:
        raise SQLGuardError(f"字段不存在：{table_name}.{column_name}")

    safe_table = quote_identifier(table_name)
    safe_column = quote_identifier(column_name)
    with readonly_connection(db_path) as connection:
        base = connection.execute(
            f"SELECT COUNT(*) AS total, COUNT({safe_column}) AS non_null, "
            f"COUNT(DISTINCT {safe_column}) AS distinct_count FROM {safe_table}"
        ).fetchone()
        result: dict[str, Any] = {
            "table": table_name,
            "column": column_name,
            "type": column["type"],
            "total_count": base["total"],
            "non_null_count": base["non_null"],
            "null_count": base["total"] - base["non_null"],
            "distinct_count": base["distinct_count"],
        }
        if any(token in column["type"].lower() for token in ("int", "real", "numeric", "float")):
            numeric = connection.execute(
                f"SELECT MIN({safe_column}) AS min_value, MAX({safe_column}) AS max_value, "
                f"AVG({safe_column}) AS avg_value FROM {safe_table}"
            ).fetchone()
            result.update(
                {
                    "min_value": numeric["min_value"],
                    "max_value": numeric["max_value"],
                    "avg_value": round(numeric["avg_value"], 4)
                    if numeric["avg_value"] is not None
                    else None,
                }
            )
    return result


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)

