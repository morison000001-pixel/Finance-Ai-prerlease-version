"""PostgreSQL-backed conversation memory store using pgvector."""
from __future__ import annotations

import logging
import os
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, Tuple

try:  # Optional dependency; only required when the memory store is enabled.
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row
except Exception:  # pragma: no cover - import guard when psycopg isn't installed
    psycopg = None  # type: ignore
    sql = None  # type: ignore
    dict_row = None  # type: ignore

logger = logging.getLogger(__name__)

DEFAULT_SCHEMA = "ai_memory"
DEFAULT_EMBED_DIM = 1536


class MemoryStoreUnavailable(RuntimeError):
    """Raised when the configured memory store cannot be initialised."""


@dataclass(frozen=True)
class MemoryStoreConfig:
    dsn: str
    schema: str = DEFAULT_SCHEMA
    embed_dim: int = DEFAULT_EMBED_DIM


class MemoryStore:
    """Thin wrapper around PostgreSQL for conversation memory features."""

    def __init__(self, config: MemoryStoreConfig) -> None:
        if psycopg is None or sql is None:
            raise MemoryStoreUnavailable("psycopg package is not available")

        self._config = config
        self._conn = self._connect()
        self._initialise()

    @classmethod
    def from_env(cls) -> Optional["MemoryStore"]:
        dsn = os.getenv("AI_MEMORY_STORE_URL")
        if not dsn:
            return None

        schema = os.getenv("AI_MEMORY_STORE_SCHEMA", DEFAULT_SCHEMA)
        embed_dim_val = os.getenv("AI_MEMORY_STORE_EMBED_DIM", str(DEFAULT_EMBED_DIM))
        try:
            embed_dim = int(embed_dim_val)
        except ValueError:
            logger.warning("Invalid AI_MEMORY_STORE_EMBED_DIM '%s'; defaulting to %s", embed_dim_val, DEFAULT_EMBED_DIM)
            embed_dim = DEFAULT_EMBED_DIM

        config = MemoryStoreConfig(dsn=dsn, schema=schema, embed_dim=embed_dim)
        try:
            return cls(config)
        except MemoryStoreUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - defensive logging
            raise MemoryStoreUnavailable(str(exc)) from exc

    def _connect(self) -> "psycopg.Connection[Any]":
        assert psycopg is not None

        options = f"-c search_path={self._config.schema},public"
        conn = psycopg.connect(self._config.dsn, autocommit=False, options=options)
        conn.execute("SET TIME ZONE 'UTC'")
        return conn

    def _initialise(self) -> None:
        assert psycopg is not None and sql is not None

        # Bootstrap schema + extension using an autocommit connection because
        # CREATE EXTENSION cannot run inside an explicit transaction.
        bootstrap = psycopg.connect(self._config.dsn, autocommit=True)
        try:
            with bootstrap.cursor() as cur:
                cur.execute(
                    sql.SQL("CREATE SCHEMA IF NOT EXISTS {}"
                    ).format(sql.Identifier(self._config.schema))
                )
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        finally:
            bootstrap.close()

        with self._conn.cursor() as cur:
            table_sql = sql.SQL(
                """
                CREATE TABLE IF NOT EXISTS {schema}.conversation_memory (
                    id BIGSERIAL PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    logged_at TIMESTAMPTZ NOT NULL,
                    prompt TEXT,
                    intent_name TEXT,
                    sentiment_score REAL,
                    sentiment_label TEXT,
                    psychology_level TEXT,
                    accepted_recommendation BOOLEAN NOT NULL DEFAULT FALSE,
                    mood_label TEXT,
                    embedding vector({embed_dim})
                )
                """
            ).format(
                schema=sql.Identifier(self._config.schema),
                embed_dim=sql.Literal(self._config.embed_dim),
            )
            cur.execute(table_sql)

            index_name = self._truncate_identifier(
                f"idx_{self._config.schema}_conversation_memory_user_time"
            )
            cur.execute(
                sql.SQL(
                    "CREATE INDEX IF NOT EXISTS {index} "
                    "ON {schema}.conversation_memory (user_id, logged_at DESC)"
                ).format(
                    index=sql.Identifier(index_name),
                    schema=sql.Identifier(self._config.schema),
                )
            )

            mood_index = self._truncate_identifier(
                f"idx_{self._config.schema}_conversation_memory_mood"
            )
            cur.execute(
                sql.SQL(
                    "CREATE INDEX IF NOT EXISTS {index} "
                    "ON {schema}.conversation_memory (mood_label)"
                ).format(
                    index=sql.Identifier(mood_index),
                    schema=sql.Identifier(self._config.schema),
                )
            )
        self._conn.commit()

    @staticmethod
    def _truncate_identifier(identifier: str) -> str:
        return identifier[:63]

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:  # pragma: no cover - defensive close
            logger.exception("Failed to close memory store connection")

    # Conversation memory API -------------------------------------------------

    def record_entry(
        self,
        *,
        user_id: str,
        logged_at: str,
        prompt: Optional[str],
        intent_name: Optional[str],
        sentiment_score: Optional[float],
        sentiment_label: Optional[str],
        psychology_level: Optional[str],
        accepted_recommendation: bool,
        mood_label: Optional[str],
    ) -> None:
        timestamp = self._coerce_timestamp(logged_at)

        with self._conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    """
                    INSERT INTO {schema}.conversation_memory (
                        user_id,
                        logged_at,
                        prompt,
                        intent_name,
                        sentiment_score,
                        sentiment_label,
                        psychology_level,
                        accepted_recommendation,
                        mood_label
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """
                ).format(schema=sql.Identifier(self._config.schema)),
                (
                    user_id,
                    timestamp,
                    prompt,
                    intent_name,
                    sentiment_score,
                    sentiment_label,
                    psychology_level,
                    accepted_recommendation,
                    mood_label,
                ),
            )
        self._conn.commit()

    def fetch_conversation_memory(self, user_id: str, *, limit: int = 20) -> Dict[str, Any]:
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                sql.SQL(
                    """
                    SELECT
                        id,
                        logged_at,
                        prompt,
                        intent_name,
                        sentiment_score,
                        sentiment_label,
                        psychology_level,
                        accepted_recommendation,
                        mood_label
                    FROM {schema}.conversation_memory
                    WHERE user_id = %s
                    ORDER BY logged_at DESC
                    LIMIT %s
                    """
                ).format(schema=sql.Identifier(self._config.schema)),
                (user_id, limit),
            )
            rows = cur.fetchall()

        items, accepted_total, mood_counter = self._format_items(rows)
        total_entries = self._count_total_entries(user_id)

        overview = {
            "total_entries": total_entries,
            "accepted_recommendations": accepted_total,
            "mood_histogram": dict(mood_counter),
            "recent_mood": items[0]["mood_label"] if items else None,
        }
        return {"items": items, "overview": overview}

    # Internal helpers --------------------------------------------------------

    def _count_total_entries(self, user_id: str) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "SELECT COUNT(*) FROM {schema}.conversation_memory WHERE user_id = %s"
                ).format(schema=sql.Identifier(self._config.schema)),
                (user_id,),
            )
            result = cur.fetchone()
        return int(result[0] if result else 0)

    def _format_items(
        self, rows: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], int, Counter[str]]:
        items: List[Dict[str, Any]] = []
        mood_counter: Counter[str] = Counter()
        accepted_total = 0

        for row in rows:
            logged_at = row.get("logged_at")
            if isinstance(logged_at, datetime):
                logged_at_iso = logged_at.astimezone(UTC).isoformat()
            else:
                logged_at_iso = str(logged_at) if logged_at is not None else None

            accepted = bool(row.get("accepted_recommendation"))
            if accepted:
                accepted_total += 1

            mood_label = row.get("mood_label") or None
            if mood_label:
                mood_counter[mood_label] += 1

            items.append(
                {
                    "logged_at": logged_at_iso,
                    "prompt": row.get("prompt"),
                    "intent_name": row.get("intent_name"),
                    "sentiment_score": row.get("sentiment_score"),
                    "sentiment_label": row.get("sentiment_label"),
                    "psychology_level": row.get("psychology_level"),
                    "accepted_recommendation": accepted,
                    "mood_label": mood_label,
                }
            )

        return items, accepted_total, mood_counter

    @staticmethod
    def _coerce_timestamp(raw: str) -> datetime:
        if isinstance(raw, datetime):
            timestamp = raw
        else:
            timestamp = datetime.fromisoformat(raw)

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        return timestamp.astimezone(UTC)

    def __del__(self) -> None:  # pragma: no cover - cleanup path
        try:
            self.close()
        except Exception:
            pass
