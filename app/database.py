"""Camada de persistência SQLite para cache CATMAT, funil CRM e monitores."""
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import DATA_DIR, DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


_DB_INITIALIZED = False


def get_connection() -> sqlite3.Connection:
    global _DB_INITIALIZED
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if not _DB_INITIALIZED:
        _DB_INITIALIZED = True
        _ensure_schema(conn)
    return conn


def init_db() -> None:
    global _DB_INITIALIZED
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_schema(conn)
        _DB_INITIALIZED = True


def _ensure_schema(conn: sqlite3.Connection) -> None:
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
    # Migração segura caso a tabela já exista sem a coluna tipo_objeto
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(search_monitors)").fetchall()]
    if "tipo_objeto" not in cols:
        conn.execute("ALTER TABLE search_monitors ADD COLUMN tipo_objeto TEXT DEFAULT 'todos'")

    # Seed initial helpful monitors if empty
    cur = conn.execute("SELECT COUNT(*) as c FROM search_monitors")
    if cur.fetchone()["c"] == 0:
        now = _utc_now()
        defaults = [
            ("Raio-X e Diagnóstico por Imagem (Brasil)", "Raio X", 6525, None, "", "", "recebendo_proposta", "todas", "material", now),
            ("Equipamentos Médico-Cirúrgicos (Classe 6515)", "", 6515, None, "", "6", "recebendo_proposta", "todas", "material", now),
            ("Engenharia Clínica e Manutenção Hospitalar", "Manutenção equipamento hospitalar", 8715, None, "", "", "recebendo_proposta", "todas", "servico", now),
            ("Serviços de Telerradiologia e Exames de Imagem", "Telerradiologia", 9311, None, "", "", "recebendo_proposta", "todas", "servico", now),
        ]
        conn.executemany(
            """
            INSERT INTO search_monitors
            (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            defaults,
        )
    conn.commit()


# --- Cache CATMAT ---

def get_cache(cache_key: str, max_age_seconds: int = 86400) -> Optional[Any]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT payload, updated_at FROM catmat_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if not row:
            return None
        try:
            updated = datetime.fromisoformat(row["updated_at"])
            age = (datetime.now(timezone.utc) - updated).total_seconds()
            if age > max_age_seconds:
                return None
            return json.loads(row["payload"])
        except Exception:
            return None


def set_cache(cache_key: str, payload: Any) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO catmat_cache (cache_key, payload, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                payload = excluded.payload,
                updated_at = excluded.updated_at
            """,
            (cache_key, json.dumps(payload, ensure_ascii=False), _utc_now()),
        )


# --- Pipeline / Funil de Oportunidades ---

def list_pipeline() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM saved_opportunities ORDER BY updated_at DESC"
        ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            try:
                item["tags"] = json.loads(item.get("tags") or "[]")
            except Exception:
                item["tags"] = []
            try:
                item["raw"] = json.loads(item.get("raw_json") or "{}")
            except Exception:
                item["raw"] = {}
            item.pop("raw_json", None)
            result.append(item)
        return result


def upsert_pipeline_item(data: dict[str, Any]) -> dict[str, Any]:
    now = _utc_now()
    opp_id = str(data["opportunity_id"])
    tags_json = json.dumps(data.get("tags") or [], ensure_ascii=False)
    raw_json = json.dumps(data.get("raw") or data, ensure_ascii=False)
    with get_connection() as conn:
        conn.execute(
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
        row = conn.execute(
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?", (opp_id,)
        ).fetchone()
        item = dict(row)
        item["tags"] = json.loads(item.get("tags") or "[]")
        item["raw"] = json.loads(item.get("raw_json") or "{}")
        item.pop("raw_json", None)
        return item


def update_pipeline_item(
    opportunity_id: str,
    stage: Optional[str] = None,
    priority: Optional[str] = None,
    notes: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        ).fetchone()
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
        conn.execute(
            """
            UPDATE saved_opportunities
            SET stage = ?, priority = ?, notes = ?, tags = ?, updated_at = ?
            WHERE opportunity_id = ?
            """,
            (new_stage, new_priority, new_notes, new_tags, _utc_now(), opportunity_id),
        )
        row = conn.execute(
            "SELECT * FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        ).fetchone()
        item = dict(row)
        item["tags"] = json.loads(item.get("tags") or "[]")
        item["raw"] = json.loads(item.get("raw_json") or "{}")
        item.pop("raw_json", None)
        return item


def delete_pipeline_item(opportunity_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM saved_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        )
        return cur.rowcount > 0


# --- Monitores Salvos ---

def list_monitors() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM search_monitors ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def create_monitor(data: dict[str, Any]) -> dict[str, Any]:
    now = _utc_now()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO search_monitors
            (nome, query_text, codigo_classe, codigo_pdm, uf, modalidade, status_filtro, fonte, tipo_objeto, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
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
            ),
        )
        row = conn.execute(
            "SELECT * FROM search_monitors WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def update_monitor_run(monitor_id: int, count: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE search_monitors SET last_run_at = ?, last_count = ? WHERE id = ?",
            (_utc_now(), count, monitor_id),
        )


def delete_monitor(monitor_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM search_monitors WHERE id = ?", (monitor_id,))
        return cur.rowcount > 0
