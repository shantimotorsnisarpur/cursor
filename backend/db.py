from __future__ import annotations

import re
import ssl
from typing import Any

import certifi
import httpx
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from backend.config import DATABASE_URL, TURSO_AUTH_TOKEN, TURSO_DATABASE_URL

USE_TURSO = bool(TURSO_DATABASE_URL and TURSO_AUTH_TOKEN)
IS_SQLITE = USE_TURSO or DATABASE_URL.startswith("sqlite")


def normalize_turso_http_url(url: str) -> str:
    clean = url.strip().rstrip("/")
    if clean.startswith("libsql://"):
        clean = "https://" + clean[len("libsql://"):]
    elif clean.startswith("ws://"):
        clean = "http://" + clean[len("ws://"):]
    elif clean.startswith("wss://"):
        clean = "https://" + clean[len("wss://"):]
    if not clean.endswith("/v2/pipeline"):
        clean = f"{clean}/v2/pipeline"
    return clean


def _encode_turso_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_turso_cell(cell: dict[str, Any]) -> Any:
    ctype = cell.get("type")
    if ctype == "null" or ctype is None:
        return None
    val = cell.get("value")
    if ctype == "integer":
        return int(val)
    if ctype == "float":
        return float(val)
    return val


_PARAM_TOKEN_RE = re.compile(r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|:([a-zA-Z_][a-zA-Z0-9_]*))")


def _compile_named_sql(sql: str, params: dict[str, Any] | None) -> tuple[str, list[dict[str, Any]]]:
    """Convert :name parameters (ignoring quoted literals) into positional ? args for Turso Hrana."""
    if not params:
        return sql, []
    args: list[dict[str, Any]] = []

    def _replace(match: re.Match[str]) -> str:
        pname = match.group(2)
        if pname is None:
            return match.group(1)
        if pname not in params:
            raise KeyError(f"Missing SQL parameter: {pname}")
        args.append(_encode_turso_arg(params[pname]))
        return "?"

    compiled_sql = _PARAM_TOKEN_RE.sub(_replace, sql)
    return compiled_sql, args


class TursoClient:
    def __init__(self, db_url: str, auth_token: str) -> None:
        self.pipeline_url = normalize_turso_http_url(db_url)
        self.headers = {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
        }
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
        self._client = httpx.Client(
            headers=self.headers,
            verify=ssl_ctx,
            timeout=httpx.Timeout(60.0, connect=15.0),
        )

    def execute_batch(self, statements: list[tuple[str, list[Any] | None]]) -> list[list[dict[str, Any]]]:
        requests_payload: list[dict[str, Any]] = []
        for sql, pos_args in statements:
            stmt: dict[str, Any] = {"sql": sql}
            if pos_args:
                stmt["args"] = [_encode_turso_arg(v) for v in pos_args]
            requests_payload.append({"type": "execute", "stmt": stmt})
        requests_payload.append({"type": "close"})

        resp = self._client.post(self.pipeline_url, json={"requests": requests_payload})
        resp.raise_for_status()
        body = resp.json()

        results_out: list[list[dict[str, Any]]] = []
        for idx, res in enumerate(body.get("results", [])[:-1]):
            if res.get("type") == "error":
                err = res.get("error", {})
                raise RuntimeError(f"Turso SQL error at stmt {idx}: {err.get('message', err)}")
            result_obj = res.get("response", {}).get("result", {})
            cols = [c["name"] for c in result_obj.get("cols", [])]
            rows = []
            for raw_row in result_obj.get("rows", []):
                rows.append({cols[i]: _decode_turso_cell(raw_row[i]) for i in range(len(cols))})
            results_out.append(rows)
        return results_out

    def query_named(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        compiled_sql, encoded_args = _compile_named_sql(sql, params)
        resp = self._client.post(
            self.pipeline_url,
            json={
                "requests": [
                    {"type": "execute", "stmt": {"sql": compiled_sql, "args": encoded_args}},
                    {"type": "close"},
                ]
            },
        )
        resp.raise_for_status()
        body = resp.json()
        first = (body.get("results") or [{}])[0]
        if first.get("type") == "error":
            err = first.get("error", {})
            raise RuntimeError(f"Turso SQL error: {err.get('message', err)}")
        result_obj = first.get("response", {}).get("result", {})
        cols = [c["name"] for c in result_obj.get("cols", [])]
        return [
            {cols[i]: _decode_turso_cell(raw_row[i]) for i in range(len(cols))}
            for raw_row in result_obj.get("rows", [])
        ]


def create_db_engine(url: str = DATABASE_URL) -> Engine:
    is_sqlite = url.startswith("sqlite")
    connect_args: dict[str, Any] = {"check_same_thread": False} if is_sqlite else {}
    eng = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA temp_store=MEMORY;")
            cursor.execute("PRAGMA cache_size=-32000;")
            cursor.close()
    return eng


turso_client: TursoClient | None = (
    TursoClient(TURSO_DATABASE_URL, TURSO_AUTH_TOKEN) if USE_TURSO else None
)
engine: Engine | None = None if USE_TURSO else create_db_engine()


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if turso_client is not None:
        return turso_client.query_named(sql, params)
    assert engine is not None
    with engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(row._mapping) for row in result]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def fetch_scalar(sql: str, params: dict[str, Any] | None = None, default: Any = None) -> Any:
    row = fetch_one(sql, params)
    if not row:
        return default
    val = next(iter(row.values()), None)
    return default if val is None else val
