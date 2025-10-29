"""Behaviour analytics primitives for conversational intelligence."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from .memory_store import MemoryStore, MemoryStoreUnavailable

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BehaviourStats:
    user_id: str
    prompt: Optional[str]
    plan_id: Optional[str]
    execution_status: Optional[str]
    executed: bool
    failed: bool


def _safe_user_id(envelope: Dict[str, Any]) -> str:
    metadata = envelope.get("metadata") or {}
    user_id = metadata.get("user_id") or "unknown"
    return str(user_id)


def extract_behaviour_stats(envelope: Dict[str, Any]) -> BehaviourStats:
    metadata = envelope.get("metadata") or {}
    plan_block = envelope.get("plan") or {}
    execution = envelope.get("execution") or {}

    status = (execution.get("status") or "NOT_EXECUTED").upper()
    executed = status not in {"NOT_EXECUTED", "SKIPPED", "PENDING"}
    failed = status == "FAILED"

    return BehaviourStats(
        user_id=_safe_user_id(envelope),
        prompt=metadata.get("prompt"),
        plan_id=plan_block.get("plan_id"),
        execution_status=status,
        executed=executed,
        failed=failed,
    )


class BehaviourStore:
    """Lightweight SQLite-backed store for user behaviour summaries."""

    def __init__(self, path: Path, *, memory_store: Optional[MemoryStore] = None) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self._path, check_same_thread=False)
        self._memory_store: Optional[MemoryStore] = memory_store
        self._memory_store_checked = memory_store is not None
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_behaviour (
                user_id TEXT PRIMARY KEY,
                prompts_total INTEGER NOT NULL,
                executions_total INTEGER NOT NULL,
                executions_failed INTEGER NOT NULL,
                last_prompt TEXT,
                last_plan_id TEXT,
                last_status TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS psychology_snapshots (
                user_id TEXT NOT NULL,
                logged_at TEXT NOT NULL,
                sentiment_score REAL NOT NULL,
                sentiment_label TEXT NOT NULL,
                psychology_score INTEGER NOT NULL,
                psychology_level TEXT NOT NULL,
                bias_flags TEXT NOT NULL,
                recommendations TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS psychology_cooldowns (
                user_id TEXT PRIMARY KEY,
                reason TEXT,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversation_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                logged_at TEXT NOT NULL,
                prompt TEXT,
                intent_name TEXT,
                sentiment_score REAL,
                sentiment_label TEXT,
                psychology_level TEXT,
                accepted_recommendation INTEGER NOT NULL DEFAULT 0,
                mood_label TEXT
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS coach_settings (
                user_id TEXT PRIMARY KEY,
                persona TEXT NOT NULL,
                tone TEXT,
                traits TEXT,
                language TEXT,
                follow_up_enabled INTEGER NOT NULL,
                follow_up_frequency TEXT,
                follow_up_time TEXT,
                follow_up_topics TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS coach_followups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                status TEXT NOT NULL,
                scheduled_at TEXT NOT NULL,
                template TEXT NOT NULL,
                context TEXT,
                created_at TEXT NOT NULL,
                delivered_at TEXT
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS guardrail_audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                conversation_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_timestamp TEXT NOT NULL,
                payload TEXT,
                received_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS guardrail_state (
                conversation_id TEXT PRIMARY KEY,
                acknowledged INTEGER NOT NULL,
                cooldown_active INTEGER NOT NULL,
                plan_status TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_coach_followups_status_schedule
            ON coach_followups (status, scheduled_at)
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_coach_followups_user_status
            ON coach_followups (user_id, status)
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_guardrail_events_conversation
            ON guardrail_audit_events (conversation_id, event_timestamp)
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_conversation_memory_user_time
            ON conversation_memory (user_id, logged_at)
            """
        )
        self._connection.commit()

    def _count_users(self) -> int:
        cursor = self._connection.execute("SELECT COUNT(*) FROM user_behaviour")
        result = cursor.fetchone()
        return int(result[0] if result else 0)

    @classmethod
    def from_env(cls) -> Optional["BehaviourStore"]:
        path = os.getenv("AI_BEHAVIOUR_STORE_PATH")
        if not path:
            return None
        store = _get_cached_store(Path(path).expanduser())

        if not store._memory_store_checked:
            store._memory_store_checked = True
            try:
                memory_store = MemoryStore.from_env()
            except MemoryStoreUnavailable as exc:
                logger.warning("Memory store unavailable: %s", exc)
                memory_store = None
            if memory_store is not None:
                store.attach_memory_store(memory_store)

        return store

    def attach_memory_store(self, memory_store: Optional[MemoryStore]) -> None:
        if memory_store is None:
            return
        self._memory_store = memory_store
        self._memory_store_checked = True

    def has_memory_store(self) -> bool:
        return self._memory_store is not None

    def update_from_envelope(self, envelope: Dict[str, Any]) -> None:
        stats = extract_behaviour_stats(envelope)
        now = datetime.now(tz=UTC).isoformat()

        with self._connection:
            self._connection.execute(
                """
                INSERT INTO user_behaviour (
                    user_id,
                    prompts_total,
                    executions_total,
                    executions_failed,
                    last_prompt,
                    last_plan_id,
                    last_status,
                    updated_at
                ) VALUES (?, 1, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    prompts_total = user_behaviour.prompts_total + 1,
                    executions_total = user_behaviour.executions_total + EXCLUDED.executions_total,
                    executions_failed = user_behaviour.executions_failed + EXCLUDED.executions_failed,
                    last_prompt = EXCLUDED.last_prompt,
                    last_plan_id = EXCLUDED.last_plan_id,
                    last_status = EXCLUDED.last_status,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    stats.user_id,
                    1 if stats.executed else 0,
                    1 if stats.failed else 0,
                    stats.prompt,
                    stats.plan_id,
                    stats.execution_status,
                    now,
                ),
            )

    def fetch_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT user_id, prompts_total, executions_total, executions_failed,
                   last_prompt, last_plan_id, last_status, updated_at
            FROM user_behaviour WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        (
            uid,
            prompts_total,
            executions_total,
            executions_failed,
            last_prompt,
            last_plan_id,
            last_status,
            updated_at,
        ) = row
        return {
            "user_id": uid,
            "prompts_total": prompts_total,
            "executions_total": executions_total,
            "executions_failed": executions_failed,
            "last_prompt": last_prompt,
            "last_plan_id": last_plan_id,
            "last_status": last_status,
            "updated_at": updated_at,
        }

    def close(self) -> None:
        self._connection.close()
        if self._memory_store is not None:
            try:
                self._memory_store.close()
            except Exception:  # pragma: no cover - defensive logging
                logger.exception("Failed closing memory store connection")

    @staticmethod
    def _derive_mood(psychology_level: Optional[str], sentiment_score: Optional[float]) -> str:
        level = (psychology_level or "").upper()
        if level == "STABLE":
            return "BALANCED"
        if level == "CAUTION":
            return "CAUTIOUS"
        if level == "CRITICAL":
            return "STRESSED"

        if sentiment_score is not None:
            if sentiment_score >= 0.25:
                return "UPBEAT"
            if sentiment_score <= -0.25:
                return "FRUSTRATED"

        return "NEUTRAL"

    @staticmethod
    def _derive_level(score: int) -> str:
        if score >= 70:
            return "STABLE"
        if score >= 40:
            return "CAUTION"
        return "CRITICAL"

    def record_conversation_memory(
        self,
        *,
        user_id: str,
        prompt: str,
        intent_name: Optional[str],
        sentiment_score: Optional[float],
        sentiment_label: Optional[str],
        psychology_level: Optional[str],
        accepted_recommendation: bool = False,
        logged_at: Optional[str] = None,
    ) -> None:
        mood = self._derive_mood(psychology_level, sentiment_score)
        timestamp = logged_at or datetime.now(tz=UTC).isoformat()
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO conversation_memory (
                    user_id,
                    logged_at,
                    prompt,
                    intent_name,
                    sentiment_score,
                    sentiment_label,
                    psychology_level,
                    accepted_recommendation,
                    mood_label
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    timestamp,
                    prompt,
                    intent_name,
                    sentiment_score,
                    sentiment_label,
                    psychology_level,
                    1 if accepted_recommendation else 0,
                    mood,
                ),
            )

        if self._memory_store is not None:
            try:
                self._memory_store.record_entry(
                    user_id=user_id,
                    logged_at=timestamp,
                    prompt=prompt,
                    intent_name=intent_name,
                    sentiment_score=sentiment_score,
                    sentiment_label=sentiment_label,
                    psychology_level=psychology_level,
                    accepted_recommendation=accepted_recommendation,
                    mood_label=mood,
                )
            except Exception:  # pragma: no cover - optional integration
                logger.exception("Failed to record conversation memory in Postgres store")

    def fetch_conversation_memory(self, user_id: str, *, limit: int = 20) -> Dict[str, Any]:
        if self._memory_store is not None:
            try:
                return self._memory_store.fetch_conversation_memory(user_id, limit=limit)
            except Exception:  # pragma: no cover - optional integration fallback
                logger.exception("Failed to fetch conversation memory from Postgres store; falling back to SQLite")

        cursor = self._connection.execute(
            """
            SELECT
                logged_at,
                prompt,
                intent_name,
                sentiment_score,
                sentiment_label,
                psychology_level,
                accepted_recommendation,
                mood_label
            FROM conversation_memory
            WHERE user_id = ?
            ORDER BY logged_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()

        items: List[Dict[str, Any]] = []
        mood_counter: Counter[str] = Counter()
        accepted_total = 0

        for (
            logged_at,
            prompt,
            intent_name,
            sentiment_score,
            sentiment_label,
            psychology_level,
            accepted_recommendation,
            mood_label,
        ) in rows:
            mood_counter[mood_label] += 1
            accepted_total += int(accepted_recommendation or 0)
            items.append(
                {
                    "logged_at": logged_at,
                    "prompt": prompt,
                    "intent_name": intent_name,
                    "sentiment_score": sentiment_score,
                    "sentiment_label": sentiment_label,
                    "psychology_level": psychology_level,
                    "accepted_recommendation": bool(accepted_recommendation),
                    "mood_label": mood_label,
                }
            )

        total_entries = self._connection.execute(
            "SELECT COUNT(*) FROM conversation_memory WHERE user_id = ?",
            (user_id,),
        ).fetchone()[0]

        overview = {
            "total_entries": int(total_entries or 0),
            "accepted_recommendations": int(accepted_total),
            "mood_histogram": dict(mood_counter),
            "recent_mood": items[0]["mood_label"] if items else None,
        }

        return {"items": items, "overview": overview}

    def aggregate_totals(self) -> Dict[str, int]:
        cursor = self._connection.execute(
            """
            SELECT
                COALESCE(SUM(prompts_total), 0),
                COALESCE(SUM(executions_total), 0),
                COALESCE(SUM(executions_failed), 0)
            FROM user_behaviour
            """,
        )
        prompts_total, executions_total, executions_failed = cursor.fetchone()
        return {
            "prompts_total": int(prompts_total or 0),
            "executions_total": int(executions_total or 0),
            "executions_failed": int(executions_failed or 0),
        }

    def record_psychology_snapshot(
        self,
        *,
        user_id: str,
        sentiment_score: float,
        sentiment_label: str,
        psychology_score: int,
        psychology_level: str,
        bias_flags: List[Dict[str, Any]],
        recommendations: List[Dict[str, Any]],
        logged_at: Optional[str] = None,
    ) -> None:
        payload_bias = json.dumps(bias_flags, ensure_ascii=False)
        payload_recommendations = json.dumps(recommendations, ensure_ascii=False)
        timestamp = logged_at or datetime.now(tz=UTC).isoformat()
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO psychology_snapshots (
                    user_id,
                    logged_at,
                    sentiment_score,
                    sentiment_label,
                    psychology_score,
                    psychology_level,
                    bias_flags,
                    recommendations
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    timestamp,
                    float(sentiment_score),
                    sentiment_label,
                    int(psychology_score),
                    psychology_level,
                    payload_bias,
                    payload_recommendations,
                ),
            )

    def fetch_recent_psychology(self, user_id: str, *, limit: int = 5) -> List[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT logged_at, sentiment_score, sentiment_label,
                   psychology_score, psychology_level,
                   bias_flags, recommendations
            FROM psychology_snapshots
            WHERE user_id = ?
            ORDER BY logged_at DESC, ROWID DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()
        snapshots: List[Dict[str, Any]] = []
        for (
            logged_at,
            sentiment_score,
            sentiment_label,
            psychology_score,
            psychology_level,
            bias_flags,
            recommendations,
        ) in rows:
            snapshots.append(
                {
                    "logged_at": logged_at,
                    "sentiment": {
                        "score": float(sentiment_score),
                        "label": sentiment_label,
                    },
                    "psychology": {
                        "score": int(psychology_score),
                        "level": psychology_level,
                    },
                    "bias_flags": json.loads(bias_flags or "[]"),
                    "recommendations": json.loads(recommendations or "[]"),
                }
            )
        return snapshots

    def upsert_cooldown(self, *, user_id: str, minutes: int, reason: str) -> None:
        minutes = max(int(minutes), 0)
        expires_at = datetime.now(tz=UTC) + timedelta(minutes=minutes)
        payload = (
            user_id,
            reason,
            expires_at.isoformat(),
            datetime.now(tz=UTC).isoformat(),
        )
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO psychology_cooldowns (user_id, reason, expires_at, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    reason = EXCLUDED.reason,
                    expires_at = EXCLUDED.expires_at,
                    created_at = EXCLUDED.created_at
                """,
                payload,
            )

    def get_active_cooldown(self, user_id: str) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT reason, expires_at FROM psychology_cooldowns
            WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        reason, expires_at_str = row
        try:
            expires_at = datetime.fromisoformat(expires_at_str)
        except ValueError:
            self.clear_cooldown(user_id)
            return None
        if expires_at <= datetime.now(tz=UTC):
            self.clear_cooldown(user_id)
            return None
        return {
            "reason": reason,
            "expires_at": expires_at.isoformat(),
        }

    def clear_cooldown(self, user_id: str) -> None:
        with self._connection:
            self._connection.execute(
                "DELETE FROM psychology_cooldowns WHERE user_id = ?",
                (user_id,),
            )

    def fetch_psychology_summary(
        self,
        user_id: str,
        *,
        lookback_days: int = 7,
    ) -> Dict[str, Any]:
        cutoff = datetime.now(tz=UTC) - timedelta(days=max(lookback_days, 1))
        cutoff_iso = cutoff.isoformat()
        cursor = self._connection.execute(
            """
            SELECT logged_at, sentiment_score, psychology_score, psychology_level, bias_flags, recommendations
            FROM psychology_snapshots
            WHERE user_id = ? AND logged_at >= ?
            ORDER BY logged_at DESC, ROWID DESC
            """,
            (user_id, cutoff_iso),
        )
        rows = cursor.fetchall()
        if not rows:
            return {
                "user_id": user_id,
                "samples": 0,
                "window_days": lookback_days,
                "average_score": None,
                "average_sentiment": None,
                "latest_level": None,
                "latest_logged_at": None,
                "latest_score": None,
                "latest_sentiment": None,
                "score_delta": None,
                "sentiment_delta": None,
                "trend": None,
                "bias_frequencies": {},
                "recommendation_frequencies": {},
            }

        sentiment_total = 0.0
        score_total = 0.0
        bias_counter: Counter[str] = Counter()
        reco_counter: Counter[str] = Counter()
        latest_level: Optional[str] = None
        latest_logged_at: Optional[str] = None
        latest_score: Optional[float] = None
        latest_sentiment: Optional[float] = None
        oldest_score: Optional[float] = None
        oldest_sentiment: Optional[float] = None

        for index, (
            logged_at,
            sentiment_score,
            psychology_score,
            psychology_level,
            bias_flags,
            recommendations,
        ) in enumerate(rows):
            sentiment_value = float(sentiment_score)
            score_value = float(psychology_score)
            sentiment_total += sentiment_value
            score_total += score_value

            if index == 0:
                latest_level = psychology_level
                latest_logged_at = logged_at
                latest_score = score_value
                latest_sentiment = sentiment_value

            oldest_score = score_value
            oldest_sentiment = sentiment_value

            for item in json.loads(bias_flags or "[]"):
                if isinstance(item, dict) and item.get("bias"):
                    bias_counter[item["bias"]] += 1
            for item in json.loads(recommendations or "[]"):
                if isinstance(item, dict) and item.get("type"):
                    reco_counter[item["type"]] += 1

        samples = len(rows)

        score_delta: Optional[float] = None
        sentiment_delta: Optional[float] = None
        trend_label: Optional[str] = None
        if latest_score is not None and oldest_score is not None:
            score_delta = latest_score - oldest_score
            if score_delta >= 5:
                trend_label = "IMPROVING"
            elif score_delta <= -5:
                trend_label = "DETERIORATING"
            else:
                trend_label = "STABLE"
        if latest_sentiment is not None and oldest_sentiment is not None:
            sentiment_delta = latest_sentiment - oldest_sentiment

        summary = {
            "user_id": user_id,
            "samples": samples,
            "window_days": lookback_days,
            "average_score": score_total / samples,
            "average_sentiment": sentiment_total / samples,
            "latest_level": latest_level,
            "latest_logged_at": latest_logged_at,
            "latest_score": latest_score,
            "latest_sentiment": latest_sentiment,
            "score_delta": score_delta,
            "sentiment_delta": sentiment_delta,
            "trend": trend_label,
            "bias_frequencies": dict(bias_counter),
            "recommendation_frequencies": dict(reco_counter),
        }
        return summary

    def fetch_financial_psychology_score(
        self,
        user_id: str,
        *,
        lookback_days: int = 30,
    ) -> Dict[str, Any]:
        summary = self.fetch_psychology_summary(user_id, lookback_days=lookback_days)
        insights = self.fetch_behaviour_insights(user_id, lookback_days=lookback_days)

        samples = int(summary.get("samples", 0) or 0)
        latest_score = summary.get("latest_score")
        average_score = summary.get("average_score")
        base_score = latest_score if latest_score is not None else average_score if average_score is not None else 50.0

        metrics = (insights or {}).get("metrics", {})
        mistakes = (insights or {}).get("mistakes", {})

        execution_rate = metrics.get("execution_rate")
        failure_rate = metrics.get("failure_rate")

        def _clamp01(value: float) -> float:
            return max(0.0, min(1.0, value))

        discipline = 0.5
        if execution_rate is not None:
            discipline = 0.5 + (execution_rate - 0.5) * 0.8
        if failure_rate is not None:
            discipline -= failure_rate * 0.4
        discipline = _clamp01(discipline)

        negative_sentiment_rate = mistakes.get("negative_sentiment_rate")
        emotional_resilience = 1.0 - (negative_sentiment_rate if negative_sentiment_rate is not None else 0.5)
        emotional_resilience = _clamp01(emotional_resilience)

        bias_counts = mistakes.get("bias_counts", {}) or {}
        unique_biases = len([bias for bias, count in bias_counts.items() if count])
        bias_variance = 1.0 - min(unique_biases, 5) / 5.0
        bias_variance = _clamp01(bias_variance)

        composite = (discipline * 0.4) + (emotional_resilience * 0.35) + (bias_variance * 0.25)
        composite_score = composite * 100.0
        final_score = int(round((float(base_score) + composite_score) / 2.0))
        final_score = max(0, min(100, final_score))

        bias_events: List[Dict[str, Any]] = []
        cursor = self._connection.execute(
            """
            SELECT logged_at, bias_flags
            FROM psychology_snapshots
            WHERE user_id = ?
            ORDER BY logged_at DESC, ROWID DESC
            LIMIT 12
            """,
            (user_id,),
        )
        for logged_at_raw, bias_flags in cursor.fetchall():
            try:
                parsed = json.loads(bias_flags or "[]")
            except (TypeError, json.JSONDecodeError):
                continue
            for entry in parsed:
                if not isinstance(entry, dict):
                    continue
                bias_name = entry.get("bias")
                if not bias_name:
                    continue
                bias_events.append(
                    {
                        "bias": bias_name,
                        "severity": (entry.get("severity") or "UNKNOWN").upper(),
                        "rationale": entry.get("rationale"),
                        "timestamp": logged_at_raw,
                    }
                )

        return {
            "user_id": user_id,
            "score": final_score,
            "level": summary.get("latest_level") or self._derive_level(final_score),
            "trend": summary.get("trend"),
            "samples": samples,
            "updated_at": summary.get("latest_logged_at"),
            "dimensions": {
                "discipline": round(discipline, 4),
                "emotional_resilience": round(emotional_resilience, 4),
                "bias_variance": round(bias_variance, 4),
            },
            "bias_events": bias_events,
        }

    def fetch_behaviour_insights(
        self,
        user_id: str,
        *,
        lookback_days: int = 30,
    ) -> Dict[str, Any]:
        profile = self.fetch_profile(user_id)
        totals = self.aggregate_totals()

        prompts_total = profile["prompts_total"] if profile else 0
        executions_total = profile["executions_total"] if profile else 0
        executions_failed = profile["executions_failed"] if profile else 0

        execution_rate = (
            executions_total / prompts_total
            if prompts_total > 0
            else None
        )
        failure_rate = (
            executions_failed / executions_total
            if executions_total > 0
            else None
        )

        cohort_prompts = totals.get("prompts_total", 0)
        cohort_executions = totals.get("executions_total", 0)
        cohort_failed = totals.get("executions_failed", 0)

        cohort_execution_rate = (
            cohort_executions / cohort_prompts
            if cohort_prompts > 0
            else None
        )
        cohort_failure_rate = (
            cohort_failed / cohort_executions
            if cohort_executions > 0
            else None
        )

        cutoff = datetime.now(tz=UTC) - timedelta(days=max(lookback_days, 1))
        user_counter: Counter[str] = Counter()
        cohort_counter: Counter[str] = Counter()
        user_bias_heatmap: Dict[str, Counter[str]] = defaultdict(Counter)
        cohort_bias_heatmap: Dict[str, Counter[str]] = defaultdict(Counter)
        user_sentiment_total = 0
        user_negative = 0
        cohort_sentiment_total = 0
        cohort_negative = 0
        user_series: List[tuple[datetime, float, float]] = []

        cursor = self._connection.execute(
            """
            SELECT user_id, sentiment_label, bias_flags, logged_at, psychology_score, sentiment_score
            FROM psychology_snapshots
            WHERE logged_at >= ?
            """,
            (cutoff.isoformat(),),
        )

        for (
            row_user_id,
            sentiment_label,
            bias_flags,
            logged_at_raw,
            psychology_score,
            sentiment_score_value,
        ) in cursor.fetchall():
            try:
                parsed_biases = json.loads(bias_flags or "[]")
            except json.JSONDecodeError:
                parsed_biases = []

            for entry in parsed_biases:
                if not isinstance(entry, dict):
                    continue
                bias_name = entry.get("bias")
                if not bias_name:
                    continue
                severity = (entry.get("severity") or "UNKNOWN").upper()
                cohort_counter[bias_name] += 1
                cohort_bias_heatmap[bias_name][severity] += 1
                if row_user_id == user_id:
                    user_counter[bias_name] += 1
                    user_bias_heatmap[bias_name][severity] += 1

            if sentiment_label:
                cohort_sentiment_total += 1
                if sentiment_label.upper() == "NEGATIVE":
                    cohort_negative += 1
                if row_user_id == user_id:
                    user_sentiment_total += 1
                    if sentiment_label.upper() == "NEGATIVE":
                        user_negative += 1

            if row_user_id == user_id and psychology_score is not None:
                try:
                    score_value = float(psychology_score)
                except (TypeError, ValueError):
                    score_value = None
                try:
                    sentiment_value = float(sentiment_score_value)
                except (TypeError, ValueError):
                    sentiment_value = None
                try:
                    logged_at_dt = datetime.fromisoformat(logged_at_raw)
                except (TypeError, ValueError):
                    logged_at_dt = None
                if score_value is not None and sentiment_value is not None and logged_at_dt is not None:
                    if logged_at_dt.tzinfo is None:
                        logged_at_dt = logged_at_dt.replace(tzinfo=UTC)
                    else:
                        logged_at_dt = logged_at_dt.astimezone(UTC)
                    user_series.append((logged_at_dt, score_value, sentiment_value))

        user_negative_rate = (
            user_negative / user_sentiment_total
            if user_sentiment_total > 0
            else None
        )
        cohort_negative_rate = (
            cohort_negative / cohort_sentiment_total
            if cohort_sentiment_total > 0
            else None
        )

        top_biases = [
            {"bias": bias, "count": count}
            for bias, count in user_counter.most_common(3)
        ]

        user_series.sort(key=lambda item: item[0])
        score_change: Optional[float] = None
        sentiment_change: Optional[float] = None
        score_direction: Optional[str] = None
        sentiment_direction: Optional[str] = None
        if len(user_series) >= 2:
            oldest = user_series[0]
            latest = user_series[-1]
            score_change = latest[1] - oldest[1]
            sentiment_change = latest[2] - oldest[2]

            def _direction(delta: Optional[float], *, threshold: float, positive_label: str = "UP", negative_label: str = "DOWN") -> Optional[str]:
                if delta is None:
                    return None
                if delta >= threshold:
                    return positive_label
                if delta <= -threshold:
                    return negative_label
                return "FLAT"

            score_direction = _direction(score_change, threshold=3.0)
            sentiment_direction = _direction(sentiment_change, threshold=0.1)

        cohort_users = self._count_users()

        return {
            "user_id": user_id,
            "lookback_days": lookback_days,
            "metrics": {
                "prompts_total": prompts_total,
                "executions_total": executions_total,
                "executions_failed": executions_failed,
                "execution_rate": execution_rate,
                "failure_rate": failure_rate,
            },
            "cohort": {
                "users": cohort_users,
                "execution_rate": cohort_execution_rate,
                "failure_rate": cohort_failure_rate,
                "execution_rate_delta": (
                    execution_rate - cohort_execution_rate
                    if execution_rate is not None and cohort_execution_rate is not None
                    else None
                ),
                "failure_rate_delta": (
                    failure_rate - cohort_failure_rate
                    if failure_rate is not None and cohort_failure_rate is not None
                    else None
                ),
            },
            "mistakes": {
                "bias_counts": dict(user_counter),
                "cohort_bias_counts": dict(cohort_counter),
                "top_biases": top_biases,
                "negative_sentiment_rate": user_negative_rate,
                "cohort_negative_sentiment_rate": cohort_negative_rate,
                "bias_heatmap": {bias: dict(counter) for bias, counter in user_bias_heatmap.items()},
                "cohort_bias_heatmap": {bias: dict(counter) for bias, counter in cohort_bias_heatmap.items()},
            },
            "trends": {
                "samples": len(user_series),
                "score_change": score_change,
                "score_direction": score_direction,
                "sentiment_change": sentiment_change,
                "sentiment_direction": sentiment_direction,
            },
        }

    def get_coach_settings(self, user_id: str) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT persona, tone, traits, language,
                   follow_up_enabled, follow_up_frequency, follow_up_time,
                   follow_up_topics, updated_at
            FROM coach_settings
            WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        (
            persona,
            tone,
            traits_json,
            language,
            follow_up_enabled,
            follow_up_frequency,
            follow_up_time,
            topics_json,
            updated_at,
        ) = row

        try:
            traits = json.loads(traits_json or "[]")
        except (TypeError, json.JSONDecodeError):
            traits = []

        try:
            topics = json.loads(topics_json or "[]")
        except (TypeError, json.JSONDecodeError):
            topics = []

        return {
            "user_id": user_id,
            "persona": {
                "name": persona,
                "tone": tone,
                "traits": traits,
                "language": language,
            },
            "follow_up": {
                "enabled": bool(follow_up_enabled),
                "frequency": follow_up_frequency,
                "time": follow_up_time,
                "topics": topics,
            },
            "updated_at": updated_at,
        }

    def upsert_coach_settings(
        self,
        *,
        user_id: str,
        persona: str,
        tone: Optional[str],
        traits: List[str],
        language: Optional[str],
        follow_up_enabled: bool,
        follow_up_frequency: Optional[str],
        follow_up_time: Optional[str],
        follow_up_topics: List[str],
        updated_at: Optional[str] = None,
    ) -> None:
        timestamp = updated_at or datetime.now(tz=UTC).isoformat()
        traits_payload = json.dumps(traits, ensure_ascii=False)
        topics_payload = json.dumps(follow_up_topics, ensure_ascii=False)
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO coach_settings (
                    user_id,
                    persona,
                    tone,
                    traits,
                    language,
                    follow_up_enabled,
                    follow_up_frequency,
                    follow_up_time,
                    follow_up_topics,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    persona = EXCLUDED.persona,
                    tone = EXCLUDED.tone,
                    traits = EXCLUDED.traits,
                    language = EXCLUDED.language,
                    follow_up_enabled = EXCLUDED.follow_up_enabled,
                    follow_up_frequency = EXCLUDED.follow_up_frequency,
                    follow_up_time = EXCLUDED.follow_up_time,
                    follow_up_topics = EXCLUDED.follow_up_topics,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    user_id,
                    persona,
                    tone,
                    traits_payload,
                    language,
                    1 if follow_up_enabled else 0,
                    follow_up_frequency,
                    follow_up_time,
                    topics_payload,
                    timestamp,
                ),
            )

    def enqueue_follow_up(
        self,
        *,
        user_id: str,
        scheduled_at: str,
        template: str,
        context: Optional[Dict[str, Any]] = None,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = json.dumps(context, ensure_ascii=False) if context is not None else None
        created_timestamp = created_at or datetime.now(tz=UTC).isoformat()
        with self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO coach_followups (
                    user_id,
                    status,
                    scheduled_at,
                    template,
                    context,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    "PENDING",
                    scheduled_at,
                    template,
                    payload,
                    created_timestamp,
                ),
            )
        follow_up_id = int(cursor.lastrowid)
        return {
            "id": follow_up_id,
            "user_id": user_id,
            "status": "PENDING",
            "scheduled_at": scheduled_at,
            "template": template,
            "context": context,
            "created_at": created_timestamp,
            "delivered_at": None,
        }

    def get_next_pending_follow_up(self, user_id: str) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT id, status, scheduled_at, template, context, created_at, delivered_at
            FROM coach_followups
            WHERE user_id = ? AND status = 'PENDING'
            ORDER BY scheduled_at ASC
            LIMIT 1
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        follow_up_id, status, scheduled_at, template, context_json, created_at, delivered_at = row
        context = None
        if context_json:
            try:
                context = json.loads(context_json)
            except (TypeError, json.JSONDecodeError):
                context = None

        return {
            "id": int(follow_up_id),
            "user_id": user_id,
            "status": status,
            "scheduled_at": scheduled_at,
            "template": template,
            "context": context,
            "created_at": created_at,
            "delivered_at": delivered_at,
        }

    def fetch_due_follow_ups(
        self,
        *,
        before: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        cutoff = before or datetime.now(tz=UTC).isoformat()
        cursor = self._connection.execute(
            """
            SELECT id, user_id, status, scheduled_at, template, context, created_at, delivered_at
            FROM coach_followups
            WHERE status = 'PENDING' AND scheduled_at <= ?
            ORDER BY scheduled_at ASC
            LIMIT ?
            """,
            (cutoff, limit),
        )
        results: List[Dict[str, Any]] = []
        for row in cursor.fetchall():
            (
                follow_up_id,
                user_id,
                status,
                scheduled_at,
                template,
                context_json,
                created_at,
                delivered_at,
            ) = row
            context = None
            if context_json:
                try:
                    context = json.loads(context_json)
                except (TypeError, json.JSONDecodeError):
                    context = None
            results.append(
                {
                    "id": int(follow_up_id),
                    "user_id": user_id,
                    "status": status,
                    "scheduled_at": scheduled_at,
                    "template": template,
                    "context": context,
                    "created_at": created_at,
                    "delivered_at": delivered_at,
                }
            )
        return results

    def mark_follow_up_sent(
        self,
        follow_up_id: int,
        *,
        delivered_at: Optional[str] = None,
    ) -> None:
        delivered_timestamp = delivered_at or datetime.now(tz=UTC).isoformat()
        with self._connection:
            self._connection.execute(
                """
                UPDATE coach_followups
                SET status = 'SENT', delivered_at = ?
                WHERE id = ?
                """,
                (delivered_timestamp, follow_up_id),
            )

    def get_follow_up_by_id(self, follow_up_id: int) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT id, user_id, status, scheduled_at, template, context, created_at, delivered_at
            FROM coach_followups
            WHERE id = ?
            """,
            (follow_up_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        (
            record_id,
            user_id,
            status,
            scheduled_at,
            template,
            context_json,
            created_at,
            delivered_at,
        ) = row

        context = None
        if context_json:
            try:
                context = json.loads(context_json)
            except (TypeError, json.JSONDecodeError):
                context = None

        return {
            "id": int(record_id),
            "user_id": user_id,
            "status": status,
            "scheduled_at": scheduled_at,
            "template": template,
            "context": context,
            "created_at": created_at,
            "delivered_at": delivered_at,
        }

    def cancel_follow_up(self, follow_up_id: int) -> None:
        with self._connection:
            self._connection.execute(
                """
                UPDATE coach_followups
                SET status = 'CANCELLED'
                WHERE id = ? AND status = 'PENDING'
                """,
                (follow_up_id,),
            )

    def cancel_pending_follow_ups(self, user_id: str) -> int:
        with self._connection:
            cursor = self._connection.execute(
                """
                UPDATE coach_followups
                SET status = 'CANCELLED'
                WHERE user_id = ? AND status = 'PENDING'
                """,
                (user_id,),
            )
        return cursor.rowcount or 0

    def record_guardrail_event(
        self,
        *,
        conversation_id: str,
        event_id: str,
        event_type: str,
        event_timestamp: str,
        payload: Dict[str, Any],
    ) -> None:
        with self._connection:
            self._connection.execute(
                """
                INSERT OR IGNORE INTO guardrail_audit_events (
                    event_id,
                    conversation_id,
                    event_type,
                    event_timestamp,
                    payload,
                    received_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    conversation_id,
                    event_type,
                    event_timestamp,
                    json.dumps(payload, ensure_ascii=False),
                    datetime.now(tz=UTC).isoformat(),
                ),
            )

    def upsert_guardrail_state(
        self,
        conversation_id: str,
        *,
        acknowledged: Optional[bool] = None,
        cooldown_active: Optional[bool] = None,
        plan_status: Optional[str] = None,
        updated_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        current = self.fetch_guardrail_state(conversation_id)
        default_timestamp = datetime.now(tz=UTC).isoformat()

        next_state = {
            "acknowledged": acknowledged
            if acknowledged is not None
            else bool(current.get("acknowledged")) if current else False,
            "cooldown_active": cooldown_active
            if cooldown_active is not None
            else bool(current.get("cooldown_active")) if current else False,
            "plan_status": plan_status
            if plan_status is not None
            else current.get("plan_status") if current else None,
            "updated_at": updated_at or (current.get("updated_at") if current else default_timestamp),
        }

        with self._connection:
            self._connection.execute(
                """
                INSERT INTO guardrail_state (conversation_id, acknowledged, cooldown_active, plan_status, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    acknowledged = excluded.acknowledged,
                    cooldown_active = excluded.cooldown_active,
                    plan_status = excluded.plan_status,
                    updated_at = excluded.updated_at
                """,
                (
                    conversation_id,
                    1 if next_state["acknowledged"] else 0,
                    1 if next_state["cooldown_active"] else 0,
                    next_state["plan_status"],
                    next_state["updated_at"],
                ),
            )

        return next_state

    def fetch_guardrail_state(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        cursor = self._connection.execute(
            """
            SELECT acknowledged, cooldown_active, plan_status, updated_at
            FROM guardrail_state
            WHERE conversation_id = ?
            """,
            (conversation_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        acknowledged, cooldown_active, plan_status, updated_at = row
        return {
            "acknowledged": bool(acknowledged),
            "cooldown_active": bool(cooldown_active),
            "plan_status": plan_status,
            "updated_at": updated_at,
        }

    def fetch_guardrail_events(
        self,
        *,
        conversation_id: Optional[str] = None,
        event_types: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT event_id, conversation_id, event_type, event_timestamp, payload, received_at FROM guardrail_audit_events"
        conditions: List[str] = []
        params: List[Any] = []

        if conversation_id:
            conditions.append("conversation_id = ?")
            params.append(conversation_id)

        if event_types:
            placeholders = ", ".join(["?"] * len(event_types))
            conditions.append(f"event_type IN ({placeholders})")
            params.extend(event_types)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY event_timestamp DESC"

        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)

        cursor = self._connection.execute(query, tuple(params))
        events: List[Dict[str, Any]] = []
        for event_id, convo_id, event_type, event_ts, payload_raw, received_at in cursor.fetchall():
            try:
                payload = json.loads(payload_raw) if payload_raw else {}
            except json.JSONDecodeError:
                payload = {}
            events.append(
                {
                    "event_id": event_id,
                    "conversation_id": convo_id,
                    "event_type": event_type,
                    "event_timestamp": event_ts,
                    "payload": payload,
                    "received_at": received_at,
                }
            )
        return events


@lru_cache(maxsize=2)
def _get_cached_store(path: Path) -> BehaviourStore:
    return BehaviourStore(path)
