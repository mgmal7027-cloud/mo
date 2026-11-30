"""SQLite persistence for workspaces, analysis history, urgent tickets, and API keys."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "rased.db"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Lightweight SQLite store for multi-workspace customer feedback operations."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspaces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    industry TEXT DEFAULT 'تجارة إلكترونية',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS analysis_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    source_name TEXT NOT NULL,
                    total INTEGER NOT NULL,
                    positive INTEGER NOT NULL,
                    negative INTEGER NOT NULL,
                    neutral INTEGER NOT NULL,
                    satisfaction_index REAL NOT NULL,
                    urgent_count INTEGER NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id)
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    sentiment TEXT NOT NULL,
                    category TEXT NOT NULL,
                    urgency TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'جديد',
                    assignee TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    suggested_reply TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id)
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    label TEXT NOT NULL,
                    api_key TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(id)
                );
                """
            )
            # Ensure default workspace exists
            row = conn.execute("SELECT id FROM workspaces WHERE id = 1").fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO workspaces (name, industry, created_at) VALUES (?, ?, ?)",
                    ("المتجر الرئيسي", "تجارة إلكترونية", _utc_now()),
                )

    # --- Workspaces ---
    def list_workspaces(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, industry, created_at FROM workspaces ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def create_workspace(self, name: str, industry: str = "عام") -> dict[str, Any]:
        clean = name.strip()
        if not clean:
            raise ValueError("اسم مساحة العمل مطلوب.")
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO workspaces (name, industry, created_at) VALUES (?, ?, ?)",
                (clean, industry.strip() or "عام", now),
            )
            return {
                "id": cur.lastrowid,
                "name": clean,
                "industry": industry.strip() or "عام",
                "created_at": now,
            }

    # --- Analysis Runs & History ---
    def save_run(
        self,
        workspace_id: int,
        source_name: str,
        report: dict[str, Any],
    ) -> int:
        summary = report["summary"]
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO analysis_runs
                (workspace_id, source_name, total, positive, negative, neutral,
                 satisfaction_index, urgent_count, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    source_name,
                    summary["total"],
                    summary["positive"],
                    summary["negative"],
                    summary["neutral"],
                    summary["satisfaction_index"],
                    summary["urgent_count"],
                    json.dumps(report, ensure_ascii=False),
                    now,
                ),
            )
            run_id = int(cur.lastrowid)

            # Auto-open tickets for urgent complaints
            for item in report.get("results", []):
                if item.get("urgency") == "عاجلة":
                    conn.execute(
                        """
                        INSERT INTO tickets
                        (workspace_id, text, sentiment, category, urgency, status, suggested_reply, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'جديد', ?, ?, ?)
                        """,
                        (
                            workspace_id,
                            item["text"],
                            item["sentiment"],
                            item["category"],
                            item["urgency"],
                            item.get("suggested_reply", ""),
                            now,
                            now,
                        ),
                    )
            return run_id

    def list_runs(self, workspace_id: int, limit: int = 25) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, workspace_id, source_name, total, positive, negative, neutral,
                       satisfaction_index, urgent_count, created_at
                FROM analysis_runs
                WHERE workspace_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM analysis_runs WHERE id = ?", (run_id,)
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            data["report"] = json.loads(data.pop("report_json"))
            return data

    # --- Tickets ---
    def create_ticket(
        self,
        workspace_id: int,
        text: str,
        sentiment: str,
        category: str,
        urgency: str,
        suggested_reply: str = "",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tickets
                (workspace_id, text, sentiment, category, urgency, status, suggested_reply, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'جديد', ?, ?, ?)
                """,
                (
                    workspace_id,
                    text,
                    sentiment,
                    category,
                    urgency,
                    suggested_reply,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM tickets WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_tickets(
        self, workspace_id: int, status: str | None = None
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status and status != "ALL":
                rows = conn.execute(
                    "SELECT * FROM tickets WHERE workspace_id = ? AND status = ? ORDER BY id DESC",
                    (workspace_id, status),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM tickets WHERE workspace_id = ? ORDER BY id DESC",
                    (workspace_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_ticket(
        self, ticket_id: int, status: str, assignee: str = "", notes: str = ""
    ) -> dict[str, Any] | None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tickets
                SET status = ?, assignee = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, assignee, notes, now, ticket_id),
            )
            row = conn.execute(
                "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
            ).fetchone()
            return dict(row) if row else None

    # --- API Keys ---
    def create_api_key(self, workspace_id: int, label: str) -> dict[str, Any]:
        key = "rased_" + secrets.token_hex(16)
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO api_keys (workspace_id, label, api_key, created_at) VALUES (?, ?, ?, ?)",
                (workspace_id, label.strip() or "تكامل خارجي", key, now),
            )
            return {
                "id": cur.lastrowid,
                "workspace_id": workspace_id,
                "label": label.strip() or "تكامل خارجي",
                "api_key": key,
                "created_at": now,
            }

    def list_api_keys(self, workspace_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, workspace_id, label, api_key, created_at FROM api_keys WHERE workspace_id = ? ORDER BY id DESC",
                (workspace_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_api_key(self, key_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))

    def verify_api_key(self, api_key: str) -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT workspace_id FROM api_keys WHERE api_key = ?", (api_key,)
            ).fetchone()
            return int(row["workspace_id"]) if row else None


_DB_INSTANCE: Database | None = None


def get_db() -> Database:
    global _DB_INSTANCE
    if _DB_INSTANCE is None:
        _DB_INSTANCE = Database()
    return _DB_INSTANCE
