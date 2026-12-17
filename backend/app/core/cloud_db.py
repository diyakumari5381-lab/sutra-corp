"""Permanent Cloud Storage Layer (PostgreSQL / Neon / Turso LibSQL / Local SQLite Fallback)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from app.config import DATABASE_URL, LOCAL_CLOUD_DB_PATH, TURSO_AUTH_TOKEN


class CloudPersistenceAdapter:
    """
    Lightweight persistence backend supporting:
      - PostgreSQL (Neon / Render Postgres / Supabase via DATABASE_URL)
      - Turso LibSQL HTTP v2 API (via libsql:// or https:// DATABASE_URL + TURSO_AUTH_TOKEN)
      - Automatic graceful fallback to local SQLite (`sutra_cloud.db`)
    Persists:
      (a) Verified Vault Nodes + 256-bit SimHash index
      (b) Quarantine / Conflict logs
      (c) Daily Evening Reports
      (d) Persistent Chat Sessions & Messages
      (e) Self-Discovered Symbolic Formulas
    """

    def __init__(self, db_path: Path | None = None, database_url: str | None = None):
        self._lock = threading.RLock()
        self.database_url = (database_url if database_url is not None else DATABASE_URL).strip()
        self.sqlite_path = db_path or LOCAL_CLOUD_DB_PATH
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.backend_kind = "sqlite_local"
        self._pg_conn = None
        self._sql_conn: sqlite3.Connection | None = None
        self._turso_url: str | None = None
        self._init_backend()

    def _init_backend(self) -> None:
        url = self.database_url
        if url.startswith(("postgres://", "postgresql://")):
            try:
                import psycopg2  # type: ignore

                self._pg_conn = psycopg2.connect(url)
                self._pg_conn.autocommit = True
                self.backend_kind = "postgresql"
                self._ensure_schema_pg()
                return
            except Exception:
                self._pg_conn = None

        if url.startswith("libsql://") or ("turso.io" in url and url.startswith("https://")):
            http_url = url.replace("libsql://", "https://", 1).rstrip("/") + "/v2/pipeline"
            self._turso_url = http_url
            try:
                self._ensure_schema_turso()
                self.backend_kind = "turso_libsql"
                return
            except Exception:
                self._turso_url = None

        if url.startswith("sqlite:///"):
            custom = Path(url.replace("sqlite:///", "", 1))
            custom.parent.mkdir(parents=True, exist_ok=True)
            self.sqlite_path = custom

        self._sql_conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
        self._sql_conn.row_factory = sqlite3.Row
        self.backend_kind = "sqlite_local"
        self._ensure_schema_sqlite()

    def _ensure_schema_sqlite(self) -> None:
        assert self._sql_conn is not None
        with self._lock:
            cur = self._sql_conn.cursor()
            cur.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS vault_nodes (
                    node_key TEXT PRIMARY KEY,
                    node_id INTEGER,
                    exact_str TEXT,
                    fp64 REAL,
                    unit TEXT,
                    si8_id INTEGER,
                    bucket_id INTEGER,
                    source_tier TEXT,
                    weight REAL,
                    summary TEXT,
                    simhash_u64_json TEXT,
                    updated_at REAL
                );
                CREATE TABLE IF NOT EXISTS vault_conflicts (
                    conflict_id TEXT PRIMARY KEY,
                    ts REAL,
                    subject TEXT,
                    claim_value TEXT,
                    claim_unit TEXT,
                    reason TEXT,
                    payload_json TEXT
                );
                CREATE TABLE IF NOT EXISTS evening_reports (
                    report_id TEXT PRIMARY KEY,
                    report_date TEXT,
                    generated_ts REAL,
                    payload_json TEXT
                );
                CREATE TABLE IF NOT EXISTS discovered_formulas (
                    formula_key TEXT PRIMARY KEY,
                    expression TEXT,
                    exact_str TEXT,
                    unit TEXT,
                    discovered_at REAL,
                    payload_json TEXT
                );
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT,
                    created_at REAL,
                    updated_at REAL
                );
                CREATE TABLE IF NOT EXISTS chat_messages (
                    msg_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    role TEXT,
                    mode TEXT,
                    status TEXT,
                    answer_text TEXT,
                    latency_ms REAL,
                    tokens_used INTEGER,
                    external_api_calls INTEGER,
                    new_model_id TEXT,
                    trace_json TEXT,
                    created_at REAL
                );
                """
            )
            self._sql_conn.commit()

    def _ensure_schema_pg(self) -> None:
        assert self._pg_conn is not None
        stmts = [
            """CREATE TABLE IF NOT EXISTS vault_nodes (
                node_key TEXT PRIMARY KEY, node_id INTEGER, exact_str TEXT, fp64 DOUBLE PRECISION,
                unit TEXT, si8_id INTEGER, bucket_id INTEGER, source_tier TEXT, weight DOUBLE PRECISION,
                summary TEXT, simhash_u64_json TEXT, updated_at DOUBLE PRECISION
            )""",
            """CREATE TABLE IF NOT EXISTS vault_conflicts (
                conflict_id TEXT PRIMARY KEY, ts DOUBLE PRECISION, subject TEXT,
                claim_value TEXT, claim_unit TEXT, reason TEXT, payload_json TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS evening_reports (
                report_id TEXT PRIMARY KEY, report_date TEXT, generated_ts DOUBLE PRECISION, payload_json TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS discovered_formulas (
                formula_key TEXT PRIMARY KEY, expression TEXT, exact_str TEXT, unit TEXT,
                discovered_at DOUBLE PRECISION, payload_json TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY, title TEXT, created_at DOUBLE PRECISION, updated_at DOUBLE PRECISION
            )""",
            """CREATE TABLE IF NOT EXISTS chat_messages (
                msg_id SERIAL PRIMARY KEY, session_id TEXT, role TEXT, mode TEXT, status TEXT,
                answer_text TEXT, latency_ms DOUBLE PRECISION, tokens_used INTEGER,
                external_api_calls INTEGER, new_model_id TEXT, trace_json TEXT, created_at DOUBLE PRECISION
            )""",
        ]
        with self._lock:
            with self._pg_conn.cursor() as cur:
                for s in stmts:
                    cur.execute(s)

    def _turso_exec(self, sql: str, args: list[Any] | None = None) -> list[dict[str, Any]]:
        assert self._turso_url is not None
        turso_args = []
        for a in (args or []):
            if a is None:
                turso_args.append({"type": "null"})
            elif isinstance(a, int) and not isinstance(a, bool):
                turso_args.append({"type": "integer", "value": str(a)})
            elif isinstance(a, float):
                turso_args.append({"type": "float", "value": a})
            else:
                turso_args.append({"type": "text", "value": str(a)})
        body = json.dumps({
            "requests": [{"type": "execute", "stmt": {"sql": sql, "args": turso_args}}, {"type": "close"}]
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if TURSO_AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {TURSO_AUTH_TOKEN}"
        req = urllib.request.Request(self._turso_url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
        res = parsed["results"][0]["response"]["result"]
        cols = [c["name"] for c in res.get("cols", [])]
        out = []
        for row in res.get("rows", []):
            item = {}
            for idx, c in enumerate(cols):
                val_obj = row[idx]
                if val_obj.get("type") == "null":
                    item[c] = None
                elif val_obj.get("type") == "integer":
                    item[c] = int(val_obj["value"])
                elif val_obj.get("type") == "float":
                    item[c] = float(val_obj["value"])
                else:
                    item[c] = val_obj.get("value")
            out.append(item)
        return out

    def _ensure_schema_turso(self) -> None:
        ddl = [
            "CREATE TABLE IF NOT EXISTS vault_nodes (node_key TEXT PRIMARY KEY, node_id INTEGER, exact_str TEXT, fp64 REAL, unit TEXT, si8_id INTEGER, bucket_id INTEGER, source_tier TEXT, weight REAL, summary TEXT, simhash_u64_json TEXT, updated_at REAL)",
            "CREATE TABLE IF NOT EXISTS vault_conflicts (conflict_id TEXT PRIMARY KEY, ts REAL, subject TEXT, claim_value TEXT, claim_unit TEXT, reason TEXT, payload_json TEXT)",
            "CREATE TABLE IF NOT EXISTS evening_reports (report_id TEXT PRIMARY KEY, report_date TEXT, generated_ts REAL, payload_json TEXT)",
            "CREATE TABLE IF NOT EXISTS discovered_formulas (formula_key TEXT PRIMARY KEY, expression TEXT, exact_str TEXT, unit TEXT, discovered_at REAL, payload_json TEXT)",
            "CREATE TABLE IF NOT EXISTS chat_sessions (session_id TEXT PRIMARY KEY, title TEXT, created_at REAL, updated_at REAL)",
            "CREATE TABLE IF NOT EXISTS chat_messages (msg_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, mode TEXT, status TEXT, answer_text TEXT, latency_ms REAL, tokens_used INTEGER, external_api_calls INTEGER, new_model_id TEXT, trace_json TEXT, created_at REAL)",
        ]
        for stmt in ddl:
            self._turso_exec(stmt)

    def _execute(self, sql_sqlite: str, params: tuple[Any, ...] = (), fetch: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            if self.backend_kind == "postgresql" and self._pg_conn is not None:
                pg_sql = sql_sqlite.replace("?", "%s")
                with self._pg_conn.cursor() as cur:
                    cur.execute(pg_sql, params)
                    if not fetch:
                        return []
                    cols = [d[0] for d in cur.description]
                    return [dict(zip(cols, row)) for row in cur.fetchall()]
            if self.backend_kind == "turso_libsql" and self._turso_url is not None:
                return self._turso_exec(sql_sqlite, list(params))
            assert self._sql_conn is not None
            cur = self._sql_conn.cursor()
            cur.execute(sql_sqlite, params)
            if fetch:
                return [dict(r) for r in cur.fetchall()]
            self._sql_conn.commit()
            return []

    def upsert_node(self, node_meta: dict[str, Any], simhash_u64: list[int] | None = None) -> None:
        key = str(node_meta["key"])
        sh_json = json.dumps([str(x) for x in (simhash_u64 or [])])
        now = time.time()
        sql = (
            "INSERT INTO vault_nodes (node_key, node_id, exact_str, fp64, unit, si8_id, bucket_id, source_tier, weight, summary, simhash_u64_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(node_key) DO UPDATE SET node_id=excluded.node_id, exact_str=excluded.exact_str, "
            "fp64=excluded.fp64, unit=excluded.unit, si8_id=excluded.si8_id, bucket_id=excluded.bucket_id, "
            "source_tier=excluded.source_tier, weight=excluded.weight, summary=excluded.summary, "
            "simhash_u64_json=excluded.simhash_u64_json, updated_at=excluded.updated_at"
        )
        self._execute(
            sql,
            (
                key,
                int(node_meta.get("node_id", 0)),
                str(node_meta.get("exact_str", "0")),
                float(node_meta.get("fp64", 0.0)),
                str(node_meta.get("unit", "DIMLESS")),
                int(node_meta.get("si8_id", 0)),
                int(node_meta.get("bucket_id", 0)),
                str(node_meta.get("source_tier", "VERIFIED_FEED")),
                float(node_meta.get("weight", 1.0)),
                str(node_meta.get("summary", ""))[:1000],
                sh_json,
                now,
            ),
        )

    def load_all_nodes(self) -> list[dict[str, Any]]:
        return self._execute("SELECT * FROM vault_nodes ORDER BY node_id ASC", fetch=True)

    def save_conflict(self, conflict: dict[str, Any]) -> None:
        cid = f"{conflict.get('subject', 'unk')}_{int(float(conflict.get('ts', time.time())) * 1000)}"
        self._execute(
            "INSERT INTO vault_conflicts (conflict_id, ts, subject, claim_value, claim_unit, reason, payload_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(conflict_id) DO NOTHING",
            (
                cid,
                float(conflict.get("ts", time.time())),
                str(conflict.get("subject", "")),
                str(conflict.get("claim_value", "")),
                str(conflict.get("claim_unit", "")),
                str(conflict.get("reason", ""))[:500],
                json.dumps(conflict),
            ),
        )

    def load_conflicts(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._execute(
            "SELECT payload_json FROM vault_conflicts ORDER BY ts DESC LIMIT ?", (limit,), fetch=True
        )
        out = []
        for r in reversed(rows):
            try:
                out.append(json.loads(r["payload_json"]))
            except Exception:
                pass
        return out

    def save_evening_report(self, report: dict[str, Any]) -> None:
        self._execute(
            "INSERT INTO evening_reports (report_id, report_date, generated_ts, payload_json) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(report_id) DO UPDATE SET payload_json=excluded.payload_json",
            (
                str(report["report_id"]),
                str(report.get("date", "")),
                float(report.get("generated_ts", time.time())),
                json.dumps(report),
            ),
        )

    def load_evening_reports(self, limit: int = 30) -> list[dict[str, Any]]:
        rows = self._execute(
            "SELECT payload_json FROM evening_reports ORDER BY generated_ts DESC LIMIT ?", (limit,), fetch=True
        )
        out = []
        for r in reversed(rows):
            try:
                out.append(json.loads(r["payload_json"]))
            except Exception:
                pass
        return out

    def save_discovered_formula(self, formula: dict[str, Any]) -> None:
        self._execute(
            "INSERT INTO discovered_formulas (formula_key, expression, exact_str, unit, discovered_at, payload_json) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(formula_key) DO UPDATE SET payload_json=excluded.payload_json",
            (
                str(formula["subject"]),
                str(formula["expression"]),
                str(formula["exact_str"]),
                str(formula["unit"]),
                float(formula.get("ts", time.time())),
                json.dumps(formula),
            ),
        )

    def load_discovered_formulas(self, limit: int = 64) -> list[dict[str, Any]]:
        rows = self._execute(
            "SELECT payload_json FROM discovered_formulas ORDER BY discovered_at DESC LIMIT ?", (limit,), fetch=True
        )
        out = []
        for r in reversed(rows):
            try:
                out.append(json.loads(r["payload_json"]))
            except Exception:
                pass
        return out

    # --- Persistent Chat Sessions & Messages (Gemini-style Sidebar) ---
    def ensure_chat_session(self, session_id: str, title: str | None = None) -> dict[str, Any]:
        now = time.time()
        clean_title = (title or "New Chat").strip()[:80]
        rows = self._execute("SELECT * FROM chat_sessions WHERE session_id = ?", (session_id,), fetch=True)
        if not rows:
            self._execute(
                "INSERT INTO chat_sessions (session_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, clean_title, now, now),
            )
            return {"session_id": session_id, "title": clean_title, "created_at": now, "updated_at": now}
        existing = rows[0]
        if title and existing.get("title") in ("New Chat", "", None):
            self._execute(
                "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE session_id = ?",
                (clean_title, now, session_id),
            )
            existing["title"] = clean_title
        else:
            self._execute("UPDATE chat_sessions SET updated_at = ? WHERE session_id = ?", (now, session_id))
        existing["updated_at"] = now
        return existing

    def append_chat_message(self, session_id: str, msg: dict[str, Any]) -> None:
        now = float(msg.get("created_at") or time.time())
        self.ensure_chat_session(session_id)
        self._execute(
            "INSERT INTO chat_messages (session_id, role, mode, status, answer_text, latency_ms, tokens_used, external_api_calls, new_model_id, trace_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                str(msg.get("role", "user")),
                str(msg.get("mode", "text")),
                str(msg.get("status", "")),
                str(msg.get("text", "")),
                float(msg.get("latency", 0.0) or 0.0),
                int(msg.get("tokens", 0) or 0),
                int(msg.get("extCalls", 0) or 0),
                str(msg.get("newModelId") or ""),
                json.dumps(msg.get("trace") or {}),
                now,
            ),
        )
        self._execute("UPDATE chat_sessions SET updated_at = ? WHERE session_id = ?", (now, session_id))

    def list_chat_sessions(self, limit: int = 40) -> list[dict[str, Any]]:
        sessions = self._execute(
            "SELECT s.session_id, s.title, s.created_at, s.updated_at, "
            "(SELECT COUNT(*) FROM chat_messages m WHERE m.session_id = s.session_id) AS message_count "
            "FROM chat_sessions s ORDER BY s.updated_at DESC LIMIT ?",
            (limit,),
            fetch=True,
        )
        return sessions

    def get_chat_session_messages(self, session_id: str) -> dict[str, Any] | None:
        rows = self._execute("SELECT * FROM chat_sessions WHERE session_id = ?", (session_id,), fetch=True)
        if not rows:
            return None
        msgs_raw = self._execute(
            "SELECT role, mode, status, answer_text, latency_ms, tokens_used, external_api_calls, new_model_id, trace_json, created_at "
            "FROM chat_messages WHERE session_id = ? ORDER BY msg_id ASC",
            (session_id,),
            fetch=True,
        )
        messages = []
        for m in msgs_raw:
            trace = {}
            if m.get("trace_json"):
                try:
                    trace = json.loads(m["trace_json"])
                except Exception:
                    trace = {}
            messages.append(
                {
                    "role": m["role"],
                    "mode": m.get("mode") or "text",
                    "status": m.get("status") or "",
                    "text": m.get("answer_text") or "",
                    "latency": m.get("latency_ms") or 0.0,
                    "tokens": m.get("tokens_used") or 0,
                    "extCalls": m.get("external_api_calls") or 0,
                    "newModelId": m.get("new_model_id") or None,
                    "trace": trace,
                    "created_at": m.get("created_at") or 0.0,
                }
            )
        return {**rows[0], "messages": messages}

    def delete_chat_session(self, session_id: str) -> bool:
        self._execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        self._execute("DELETE FROM chat_sessions WHERE session_id = ?", (session_id,))
        return True

    def stats(self) -> dict[str, Any]:
        nodes = self._execute("SELECT COUNT(*) AS c FROM vault_nodes", fetch=True)[0]["c"]
        sessions = self._execute("SELECT COUNT(*) AS c FROM chat_sessions", fetch=True)[0]["c"]
        reports = self._execute("SELECT COUNT(*) AS c FROM evening_reports", fetch=True)[0]["c"]
        return {
            "backend_kind": self.backend_kind,
            "database_configured": bool(self.database_url),
            "sqlite_path": str(self.sqlite_path) if self.backend_kind == "sqlite_local" else None,
            "persisted_nodes": int(nodes),
            "persisted_chat_sessions": int(sessions),
            "persisted_reports": int(reports),
        }

    def close(self) -> None:
        with self._lock:
            if self._sql_conn is not None:
                self._sql_conn.close()
                self._sql_conn = None
            if self._pg_conn is not None:
                self._pg_conn.close()
                self._pg_conn = None
