"""Camada de persistência híbrida (Neon PostgreSQL em nuvem / SQLite local) para cache, funil CRM e monitores."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from app.config import DATA_DIR, DATABASE_URL, DB_PATH

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

_SCHEMA_READY = False


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_pg_url() -> str:
    url = (
        os.getenv("DATABASE_URL")
        or os.getenv("POSTGRES_URL")
        or os.getenv("NEON_DATABASE_URL")
        or DATABASE_URL
        or ""
    ).strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    return url


def is_postgres() -> bool:
    url = _get_pg_url()
    return bool(url.startswith("postgresql://") and psycopg is not None)


def get_db_status() -> dict[str, Any]:
    if is_postgres():
        return {
            "engine": "postgresql",
            "label": "Neon Postgres (Nuvem)",
            "persistent": True,
        }
    is_vercel = bool(os.getenv("VERCEL"))
    return {
        "engine": "sqlite",
        "label": "SQLite (/tmp temporário)" if is_vercel else "SQLite Local",
        "persistent": not is_vercel,
    }


@contextmanager
def _db_session() -> Iterator[tuple[Any, bool]]:
    """Abre conexão curta e segura (Postgres/Neon ou SQLite), garantindo schema inicializado."""
    global _SCHEMA_READY
    use_pg = is_postgres()
    if use_pg:
        conn = psycopg.connect(_get_pg_url(), row_factory=dict_row, connect_timeout=10)
        try:
            if not _SCHEMA_READY:
                _ensure_schema_pg(conn)
                _SCHEMA_READY = True
            yield conn, True
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    else:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            if not _SCHEMA_READY:
                _ensure_schema_sqlite(conn)
                _SCHEMA_READY = True
            yield conn, False
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _seed_monitors_data() -> list[tuple[Any, ...]]:
    now = _utc_now()
    return [
        ("Raio-X e Diagnóstico por Imagem (Brasil)", "Raio X", 6525, None, "", "", "recebendo_proposta", "todas", "material", now),
        ("Equipamentos Médico-Cirúrgicos (Classe 6515)", "", 6515, None, "", "6", "recebendo_proposta", "todas", "material", now),
        ("Engenharia Clínica e Manutenção Hospitalar", "Manutenção equipamento hospitalar", 8715, None, "", "", "recebendo_proposta", "todas", "servico", now),
        ("Serviços de Telerradiologia e Exames de Imagem", "Telerradiologia", 9311, None, "", "", "recebendo_proposta", "todas", "servico", now),
    ]


def _ensure_schema_sqlite(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS catmat_cache (
            cache_key TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS saved_opportunities (
            opportunity_id TEXT PRIMARY KEY,
            numero_controle_pncp TEXT,
            orgao_nome TEXT NOT NULL,
            uf TEXT,
            municipio TEXT,
            modalidade TEXT,
            objeto TEXT NOT NULL,
            valor_estimado REAL DEFAULT 0,
            data_encerramento TEXT,
            url_pncp TEXT,
            fonte TEXT,
            stage TEXT NOT NULL DEFAULT 'prospeccao',
            priority TEXT NOT NULL DEFAULT 'media',
            notes TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            raw_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS search_monitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            query_text TEXT DEFAULT '',
            codigo_classe INTEGER,
            codigo_pdm INTEGER,
            uf TEXT DEFAULT '',
            modalidade TEXT DEFAULT '',
            status_filtro TEXT DEFAULT 'recebendo_proposta',
            fonte TEXT DEFAULT 'todas',
            tipo_objeto TEXT DEFAULT 'todos',
            created_at TEXT NOT NULL,
            last_run_at TEXT,
            last_count INTEGER DEFAULT 0
        );
        """
    )
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(search_monitors)").fetchall()]
    if "tipo_objeto" not in cols:
        conn.execute("ALTER TABLE search_monitors ADD COLUMN tipo_objeto TEXT DEFAULT 'todos'")

    cur = conn.execute("SELECT COUNT(*) as c FROM search_monitors")
    if cur.fetchone()["c"] == 0:
        conn.executemany(
            """
            INSERT INTO search_monitors
            (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _seed_monitors_data(),
        )
    conn.commit()


def _ensure_schema_pg(conn: Any) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS catmat_cache (
                cache_key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_opportunities (
                opportunity_id TEXT PRIMARY KEY,
                numero_controle_pncp TEXT,
                orgao_nome TEXT NOT NULL,
                uf TEXT,
                municipio TEXT,
                modalidade TEXT,
                objeto TEXT NOT NULL,
                valor_estimado DOUBLE PRECISION DEFAULT 0,
                data_encerramento TEXT,
                url_pncp TEXT,
                fonte TEXT,
                stage TEXT NOT NULL DEFAULT 'prospeccao',
                priority TEXT NOT NULL DEFAULT 'media',
                notes TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                raw_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS search_monitors (
                id SERIAL PRIMARY KEY,
                nome TEXT NOT NULL,
                query_text TEXT DEFAULT '',
                codigo_classe INTEGER,
                codigo_pdm INTEGER,
                uf TEXT DEFAULT '',
                modalidade TEXT DEFAULT '',
                status_filtro TEXT DEFAULT 'recebendo_proposta',
                fonte TEXT DEFAULT 'todas',
                tipo_objeto TEXT DEFAULT 'todos',
                created_at TEXT NOT NULL,
                last_run_at TEXT,
                last_count INTEGER DEFAULT 0
            )
            """
        )
        cur.execute("SELECT COUNT(*) AS c FROM search_monitors")
        row = cur.fetchone()
        if row and row["c"] == 0:
            cur.executemany(
                """
                INSERT INTO search_monitors
                (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                _seed_monitors_data(),
            )
    conn.commit()


def init_db() -> None:
    global _SCHEMA_READY
    _SCHEMA_READY = False
    with _db_session():
        pass


def _sql(query: str, use_pg: bool) -> str:
    return query.replace("?", "%s") if use_pg else query


def _fetchone(conn: Any, use_pg: bool, query: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
    q = _sql(query, use_pg)
    if use_pg:
        with conn.cursor() as cur:
            cur.execute(q, params)
            row = cur.fetchone()
            return dict(row) if row else None
    row = conn.execute(q, params).fetchone()
    return dict(row) if row else None


def _fetchall(conn: Any, use_pg: bool, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    q = _sql(query, use_pg)
    if use_pg:
        with conn.cursor() as cur:
            cur.execute(q, params)
            return [dict(r) for r in cur.fetchall()]
    return [dict(r) for r in conn.execute(q, params).fetchall()]


def _execute(conn: Any, use_pg: bool, query: str, params: tuple[Any, ...] = ()) -> int:
    q = _sql(query, use_pg)
    if use_pg:
        with conn.cursor() as cur:
            cur.execute(q, params)
            return cur.rowcount
    cur = conn.execute(q, params)
    return cur.rowcount


# --- Cache CATMAT / CATSER ---

def get_cache(cache_key: str, max_age_seconds: int = 86400) -> Optional[Any]:
    try:
        with _db_session() as (conn, use_pg):
            row = _fetchone(
                conn,
                use_pg,
                "SELECT payload, updated_at FROM catmat_cache WHERE cache_key = ?",
                (cache_key,),
            )
            if not row:
                return None
            updated = datetime.fromisoformat(row["updated_at"])
            age = (datetime.now(timezone.utc) - updated).total_seconds()
            if age > max_age_seconds:
                return None
            return json.loads(row["payload"])
    except Exception:
        return None


def set_cache(cache_key: str, payload: Any) -> None:
    try:
        with _db_session() as (conn, use_pg):
            _execute(
                conn,
                use_pg,
                """
                INSERT INTO catmat_cache (cache_key, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (cache_key, json.dumps(payload, ensure_ascii=False), _utc_now()),
            )
    except Exception:
        pass


# --- Pipeline / Funil de Oportunidades ---

def _hydrate_pipeline_row(item: dict[str, Any]) -> dict[str, Any]:
    try:
        item["tags"] = json.loads(item.get("tags") or "[]")
    except Exception:
        item["tags"] = []
    try:
        item["raw"] = json.loads(item.get("raw_json") or "{}")
    except Exception:
        item["raw"] = {}
    item.pop("raw_json", None)
    return item


def list_pipeline() -> list[dict[str, Any]]:
    with _db_session() as (conn, use_pg):
        rows = _fetchall(conn, use_pg, "SELECT * FROM saved_opportunities ORDER BY updated_at DESC")
        return [_hydrate_pipeline_row(r) for r in rows]


def upsert_pipeline_item(data: dict[str, Any]) -> dict[str, Any]:
    now = _utc_now()
    opp_id = str(data["opportunity_id"])
    tags_json = json.dumps(data.get("tags") or [], ensure_ascii=False)
    raw_json = json.dumps(data.get("raw") or data, ensure_ascii=False)
    with _db_session() as (conn, use_pg):
        _execute(
            conn,
            use_pg,
            """
            INSERT INTO saved_opportunities (
                opportunity_id, numero_controle_pncp, orgao_nome, uf, municipio,
                modalidade, objeto, valor_estimado, data_encerramento, url_pncp,
                fonte, stage, priority, notes, tags, raw_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(opportunity_id) DO UPDATE SET
                stage = excluded.stage,
                priority = excluded.priority,
                notes = excluded.notes,
                tags = excluded.tags,
                updated_at = excluded.updated_at
            """,
            (
                opp_id,
                data.get("numero_controle_pncp") or "",
                data.get("orgao_nome") or "Órgão não informado",
                data.get("uf") or "",
                data.get("municipio") or "",
                data.get("modalidade") or "",
                data.get("objeto") or "",
                float(data.get("valor_estimado") or 0),
                data.get("data_encerramento") or "",
                data.get("url_pncp") or "",
                data.get("fonte") or "PNCP",
                data.get("stage") or "prospeccao",
                data.get("priority") or "media",
                data.get("notes") or "",
                tags_json,
                raw_json,
                now,
                now,
            ),
        )
        row = _fetchone(
            conn,
            use_pg,
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?",
            (opp_id,),
        )
        return _hydrate_pipeline_row(row or {})


def update_pipeline_item(
    opportunity_id: str,
    stage: Optional[str] = None,
    priority: Optional[str] = None,
    notes: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Optional[dict[str, Any]]:
    with _db_session() as (conn, use_pg):
        existing = _fetchone(
            conn,
            use_pg,
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        )
        if not existing:
            return None
        new_stage = stage if stage is not None else existing["stage"]
        new_priority = priority if priority is not None else existing["priority"]
        new_notes = notes if notes is not None else existing["notes"]
        new_tags = (
            json.dumps(tags, ensure_ascii=False)
            if tags is not None
            else existing["tags"]
        )
        _execute(
            conn,
            use_pg,
            """
            UPDATE saved_opportunities
            SET stage = ?, priority = ?, notes = ?, tags = ?, updated_at = ?
            WHERE opportunity_id = ?
            """,
            (new_stage, new_priority, new_notes, new_tags, _utc_now(), opportunity_id),
        )
        row = _fetchone(
            conn,
            use_pg,
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        )
        return _hydrate_pipeline_row(row or {})


def delete_pipeline_item(opportunity_id: str) -> bool:
    with _db_session() as (conn, use_pg):
        count = _execute(
            conn,
            use_pg,
            "DELETE FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        )
        return count > 0


# --- Monitores Salvos ---

def list_monitors() -> list[dict[str, Any]]:
    with _db_session() as (conn, use_pg):
        return _fetchall(conn, use_pg, "SELECT * FROM search_monitors ORDER BY id DESC")


def create_monitor(data: dict[str, Any]) -> dict[str, Any]:
    now = _utc_now()
    params = (
        data["nome"],
        data.get("query_text") or "",
        data.get("codigo_classe"),
        data.get("codigo_pdm"),
        data.get("uf") or "",
        data.get("modalidade") or "",
        data.get("status_filtro") or "recebendo_proposta",
        data.get("fonte") or "todas",
        data.get("tipo_objeto") or "todos",
        now,
    )
    with _db_session() as (conn, use_pg):
        if use_pg:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO search_monitors
                    (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    params,
                )
                return dict(cur.fetchone())
        cur = conn.execute(
            """
            INSERT INTO search_monitors
            (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            params,
        )
        row = conn.execute(
            "SELECT * FROM search_monitors WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def update_monitor_run(monitor_id: int, count: int) -> None:
    with _db_session() as (conn, use_pg):
        _execute(
            conn,
            use_pg,
            "UPDATE search_monitors SET last_run_at = ?, last_count = ? WHERE id = ?",
            (_utc_now(), count, monitor_id),
        )


def delete_monitor(monitor_id: int) -> bool:
    with _db_session() as (conn, use_pg):
        count = _execute(
            conn,
            use_pg,
            "DELETE FROM search_monitors WHERE id = ?",
            (monitor_id,),
        )
        return count > 0
