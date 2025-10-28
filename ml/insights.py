"""Phase A analytics helpers for indicator combinations, explanations, and meta-evaluation.

This module centralises access to precomputed feature-analysis artefacts produced by
``ml/analyze_features.py`` and the XGBoost training report emitted by
``ml/train_xgboost.py``.  It provides lightweight utilities that can be used at
runtime by the orchestrator to enrich plans, log explanations, and triage
strategy candidates before expensive executions.

The design deliberately keeps all IO lazy and optional:
- If the analysis or training-report files are missing, the helpers fall back to
  empty data structures so the orchestrator can continue operating with
  heuristic outputs.
- Paths can be overridden via the ``AI_FEATURE_ANALYSIS_PATH`` and
  ``AI_TRAINING_REPORT_PATH`` environment variables, enabling test fixtures or
  alternate models without code changes.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

_DEFAULT_ANALYSIS_PATH = Path("ml/models/solana_feature_analysis.json")
_DEFAULT_TRAINING_REPORT_PATH = Path("ml/models/solana_scalper_training_report.json")


@dataclass(frozen=True)
class IndicatorCombination:
    """Represents a ranked indicator feature subset."""

    features: Tuple[str, ...]
    score: float
    metrics: Dict[str, float]
    rationale: str

    def as_dict(self) -> Dict[str, object]:
        return {
            "features": list(self.features),
            "score": self.score,
            "metrics": self.metrics,
            "rationale": self.rationale,
        }


class FeatureAnalysisRepository:
    """Loads and caches feature-analysis and training-report artefacts."""

    def __init__(
        self,
        analysis_path: Path | None = None,
        training_report_path: Path | None = None,
    ) -> None:
        self._analysis_path = analysis_path or default_feature_analysis_path()
        self._training_report_path = training_report_path or default_training_report_path()
        self._analysis_cache: Optional[Dict[str, object]] = None
        self._training_cache: Optional[Dict[str, object]] = None
        self._lock = Lock()

    @property
    def analysis_path(self) -> Path:
        return self._analysis_path

    @property
    def training_report_path(self) -> Path:
        return self._training_report_path

    @classmethod
    def from_env(cls) -> "FeatureAnalysisRepository":
        analysis = os.getenv("AI_FEATURE_ANALYSIS_PATH")
        training = os.getenv("AI_TRAINING_REPORT_PATH")
        analysis_path = Path(analysis) if analysis else None
        training_path = Path(training) if training else None
        return cls(analysis_path=analysis_path, training_report_path=training_path)

    def _load_json(self, path: Path) -> Dict[str, object]:
        if not path:
            return {}
        try:
            with path.expanduser().open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            return {}

    def _ensure_analysis(self) -> Dict[str, object]:
        with self._lock:
            if self._analysis_cache is None:
                self._analysis_cache = self._load_json(self.analysis_path)
            return self._analysis_cache

    def _ensure_training(self) -> Dict[str, object]:
        with self._lock:
            if self._training_cache is None:
                self._training_cache = self._load_json(self.training_report_path)
            return self._training_cache

    def subset_metrics(self) -> List[Dict[str, object]]:
        analysis = self._ensure_analysis()
        metrics = analysis.get("subset_metrics")
        if isinstance(metrics, list):
            return [m for m in metrics if isinstance(m, dict)]
        return []

    def training_metrics(self) -> Dict[str, object]:
        report = self._ensure_training()
        metrics = report.get("metrics")
        if not isinstance(metrics, dict):
            return {}

        payload: Dict[str, object] = {}
        flags: List[str] = []

        accuracy = metrics.get("accuracy")
        if _is_finite_number(accuracy):
            payload["accuracy"] = float(accuracy)
        else:
            flags.append("accuracy_unavailable")

        classification = metrics.get("classification_report")
        if isinstance(classification, dict):
            cleaned: Dict[str, Dict[str, float]] = {}
            for label, stats in classification.items():
                if not isinstance(stats, dict):
                    continue
                cleaned_stats: Dict[str, float] = {}
                for key, value in stats.items():
                    if _is_finite_number(value):
                        cleaned_stats[str(key)] = float(value)
                if cleaned_stats:
                    cleaned[str(label)] = cleaned_stats
            if cleaned:
                payload["classification_report"] = cleaned

        if flags:
            payload["flags"] = flags

        return payload

    def summary(self) -> Dict[str, object]:
        analysis = self._ensure_analysis()
        summary = analysis.get("summary")
        return summary if isinstance(summary, dict) else {}

    def logistic_coefficients(self) -> Dict[str, float]:
        analysis = self._ensure_analysis()
        coefficients = analysis.get("logistic_coefficients")
        if not isinstance(coefficients, dict):
            return {}
        return {
            str(key): float(value)
            for key, value in coefficients.items()
            if _is_finite_number(value)
        }

    def logistic_intercept(self) -> Optional[float]:
        analysis = self._ensure_analysis()
        value = analysis.get("logistic_intercept")
        if _is_finite_number(value):
            return float(value)
        return None

    def logistic_scaler(self) -> Dict[str, Dict[str, float]]:
        analysis = self._ensure_analysis()
        scaler = analysis.get("logistic_scaler")
        if isinstance(scaler, dict):
            cleaned: Dict[str, Dict[str, float]] = {}
            for feature, stats in scaler.items():
                if isinstance(stats, dict):
                    mean = stats.get("mean")
                    scale = stats.get("scale")
                    if _is_finite_number(mean) and _is_finite_number(scale):
                        cleaned[str(feature)] = {
                            "mean": float(mean),
                            "scale": float(scale),
                        }
            return cleaned
        return {}

    def best_subset_threshold(self) -> Optional[float]:
        summary = self.summary()
        threshold = summary.get("best_subset_threshold")
        if _is_finite_number(threshold):
            return float(threshold)
        return None

    def logistic_default_threshold(self) -> Optional[float]:
        summary = self.summary()
        threshold = summary.get("logistic_default_threshold")
        if _is_finite_number(threshold):
            return float(threshold)
        return None

    def ranked_features(self) -> List[Tuple[str, float]]:
        summary = self.summary()
        ranked = summary.get("xgboost_ranked_features")
        if isinstance(ranked, dict) and ranked:
            return [
                (str(name), float(score))
                for name, score in sorted(ranked.items(), key=lambda item: item[1], reverse=True)
                if _is_finite_number(score)
            ]
        report = self._ensure_training()
        gain = report.get("feature_importance_gain_top20")
        ranked_list: List[Tuple[str, float]] = []
        if isinstance(gain, list):
            for entry in gain:
                if isinstance(entry, (list, tuple)) and len(entry) >= 2 and _is_finite_number(entry[1]):
                    ranked_list.append((str(entry[0]), float(entry[1])))
        shap_summary = self.shap_summary()
        if shap_summary:
            for feature, value in shap_summary.items():
                ranked_list.append((feature, value))
        seen: Dict[str, float] = {}
        for feature, value in ranked_list:
            if feature not in seen or value > seen[feature]:
                seen[feature] = value
        return sorted(seen.items(), key=lambda item: item[1], reverse=True)

    def shap_summary(self) -> Dict[str, float]:
        report = self._ensure_training()
        shap = report.get("feature_shap_mean_abs")
        if isinstance(shap, dict) and shap and "error" not in shap:
            return {
                str(feature): float(value)
                for feature, value in shap.items()
                if _is_finite_number(value)
            }
        return {}

    def feature_columns(self) -> List[str]:
        report = self._ensure_training()
        dataset = report.get("dataset")
        if isinstance(dataset, dict):
            columns = dataset.get("feature_columns")
            if isinstance(columns, list):
                return [str(col) for col in columns]
        # Fall back to keys taken from coefficients
        return list(self.logistic_coefficients().keys())


def _is_finite_number(value: object) -> bool:
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


class IndicatorCombinationRecommender:
    """Ranks indicator combinations from analysis artefacts."""

    def __init__(self, repository: FeatureAnalysisRepository) -> None:
        self._repository = repository

    def recommend(
        self,
        *,
        symbol: str,
        timeframe: str,
        top_n: int = 5,
        min_support: int = 10,
    ) -> List[IndicatorCombination]:
        metrics = self._repository.subset_metrics()
        if not metrics:
            return []

        scored: List[IndicatorCombination] = []
        for entry in metrics:
            features = entry.get("features")
            if not isinstance(features, list) or not features:
                continue
            support_positive = _coerce_float(entry.get("support_positive"), default=0.0)
            if support_positive < float(min_support):
                continue
            score = self._compute_score(entry)
            rationale = self._build_rationale(entry)
            scored.append(
                IndicatorCombination(
                    features=tuple(str(feature) for feature in features),
                    score=score,
                    metrics={
                        key: _coerce_float(entry.get(key))
                        for key in ("accuracy", "f1_positive", "precision_positive", "recall_positive")
                        if entry.get(key) is not None
                    },
                    rationale=rationale,
                )
            )

        scored.sort(key=lambda combo: combo.score, reverse=True)
        return scored[:top_n]

    def _compute_score(self, entry: Dict[str, object]) -> float:
        accuracy = _coerce_float(entry.get("accuracy"))
        f1 = _coerce_float(entry.get("f1_positive"))
        precision = _coerce_float(entry.get("precision_positive"))
        recall = _coerce_float(entry.get("recall_positive"))
        support = _coerce_float(entry.get("support_positive"), default=0.0)
        components = [
            0.4 * (f1 if f1 is not None else 0.0),
            0.3 * (accuracy if accuracy is not None else 0.0),
            0.2 * (precision if precision is not None else 0.0),
            0.1 * (recall if recall is not None else 0.0),
            min(support / 1000.0, 0.1),
        ]
        score = sum(components)
        return round(max(min(score, 1.0), 0.0), 6)

    def _build_rationale(self, entry: Dict[str, object]) -> str:
        parts: List[str] = []
        precision = _coerce_float(entry.get("precision_positive"))
        recall = _coerce_float(entry.get("recall_positive"))
        f1 = _coerce_float(entry.get("f1_positive"))
        accuracy = _coerce_float(entry.get("accuracy"))
        support = _coerce_float(entry.get("support_positive"))
        if f1 is not None:
            parts.append(f"F1⁺={f1:.2f}")
        if precision is not None and recall is not None:
            parts.append(f"P⁺={precision:.2f}/R⁺={recall:.2f}")
        if accuracy is not None:
            parts.append(f"Acc={accuracy:.2f}")
        if support is not None:
            parts.append(f"Support⁺={int(support)}")
        return ", ".join(parts)


class MetaEvaluator:
    """Scores strategy candidates before execution."""

    def __init__(self, repository: FeatureAnalysisRepository) -> None:
        self._repository = repository

    def evaluate(
        self,
        blueprint: object,
        combinations: Sequence[IndicatorCombination] | None = None,
    ) -> Optional[Dict[str, object]]:
        feature_columns = set(self._repository.feature_columns())
        if not feature_columns:
            return None

        plan_feature_set = _extract_plan_features(blueprint, feature_columns)
        coefficients = self._repository.logistic_coefficients()
        if not coefficients:
            # Without coefficients we cannot produce a meaningful score.
            return None

        positive_total = sum(max(weight, 0.0) for weight in coefficients.values()) or 1.0
        covered_weight = 0.0
        drivers: List[Dict[str, object]] = []
        for feature, weight in sorted(
            coefficients.items(),
            key=lambda item: abs(item[1]),
            reverse=True,
        ):
            if feature in plan_feature_set:
                drivers.append({"feature": feature, "coefficient": round(weight, 6)})
                if weight > 0:
                    covered_weight += weight

        coverage_ratio = covered_weight / positive_total if positive_total else 0.0

        best_combo_info: Optional[Dict[str, object]] = None
        best_combo_score = 0.0
        combinations = combinations or []
        for combo in combinations:
            overlap = plan_feature_set.intersection(combo.features)
            overlap_size = len(overlap)
            if overlap_size == 0:
                continue
            if combo.score > best_combo_score:
                best_combo_score = combo.score
                best_combo_info = {
                    "features": list(combo.features),
                    "score": combo.score,
                    "overlap": sorted(overlap),
                    "rationale": combo.rationale,
                }

        final_score = _bound_score(0.55 * best_combo_score + 0.45 * coverage_ratio)

        thresholds: Dict[str, object] = {}
        default_threshold = self._repository.logistic_default_threshold()
        best_threshold = self._repository.best_subset_threshold()
        if default_threshold is not None:
            thresholds["logistic_default"] = default_threshold
        if best_threshold is not None:
            thresholds["best_subset"] = best_threshold

        return {
            "score": round(final_score, 6),
            "coverage_ratio": round(coverage_ratio, 6),
            "drivers": drivers[:8],
            "best_combination": best_combo_info,
            "thresholds": thresholds,
            "plan_feature_count": len(plan_feature_set),
        }


class ExplainabilityEngine:
    """Builds explanation payloads for plans and generated signals."""

    def __init__(self, repository: FeatureAnalysisRepository) -> None:
        self._repository = repository

    def plan_explanations(
        self,
        blueprint: object,
        combinations: Sequence[IndicatorCombination] | None = None,
    ) -> Dict[str, object]:
        feature_columns = set(self._repository.feature_columns())
        plan_feature_set = _extract_plan_features(blueprint, feature_columns)
        shap_summary = self._repository.shap_summary()
        coefficients = self._repository.logistic_coefficients()
        ranked = self._repository.ranked_features()

        top_features: List[Dict[str, object]] = []
        for feature, importance in ranked[:10]:
            top_features.append(
                {
                    "feature": feature,
                    "importance": round(float(importance), 6),
                    "coefficient": _maybe_round(coefficients.get(feature)),
                    "selected": feature in plan_feature_set,
                }
            )

        combination_explanations: List[Dict[str, object]] = []
        combinations = combinations or []
        for combo in combinations:
            overlap = plan_feature_set.intersection(combo.features)
            combination_explanations.append(
                {
                    "features": list(combo.features),
                    "score": combo.score,
                    "overlap": sorted(overlap),
                    "rationale": combo.rationale,
                }
            )

        return {
            "top_features": top_features,
            "shap_summary": {
                feature: round(value, 6) for feature, value in shap_summary.items()
            } if shap_summary else {},
            "combinations": combination_explanations,
            "plan_feature_count": len(plan_feature_set),
        }

    def signal_explanations(self, top_n: int = 8) -> Dict[str, object]:
        ranked = self._repository.ranked_features()
        coefficients = self._repository.logistic_coefficients()
        explanations: List[Dict[str, object]] = []
        for feature, importance in ranked[:top_n]:
            explanations.append(
                {
                    "feature": feature,
                    "importance": round(float(importance), 6),
                    "coefficient": _maybe_round(coefficients.get(feature)),
                }
            )
        thresholds: Dict[str, float] = {}
        default_threshold = self._repository.logistic_default_threshold()
        best_threshold = self._repository.best_subset_threshold()
        if default_threshold is not None:
            thresholds["logistic_default"] = default_threshold
        if best_threshold is not None:
            thresholds["best_subset"] = best_threshold
        return {
            "feature_rank": explanations,
            "thresholds": thresholds,
        }


# -- Helper utilities ----------------------------------------------------------------


def _bound_score(score: float) -> float:
    return max(0.0, min(1.0, score))


def _maybe_round(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), 6)


def _coerce_float(value: object, *, default: Optional[float] = None) -> Optional[float]:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_plan_features(blueprint: object, feature_columns: Iterable[str]) -> set[str]:
    candidate_columns = set(str(col) for col in feature_columns)
    result: set[str] = set()

    if blueprint is None:
        return result

    indicators = getattr(blueprint, "indicators", None)
    if isinstance(indicators, list):
        for spec in indicators:
            identifier = getattr(spec, "id", "")
            if not isinstance(identifier, str):
                continue
            result.update(_features_for_indicator(identifier, candidate_columns))
            metadata = getattr(spec, "metadata", None)
            if isinstance(metadata, dict):
                features = metadata.get("features")
                if isinstance(features, list):
                    for feature in features:
                        if feature in candidate_columns:
                            result.add(feature)
    return result


def _features_for_indicator(indicator_id: str, feature_columns: Iterable[str]) -> set[str]:
    slug = indicator_id.lower().replace("-", "_")
    matches: set[str] = set()
    for column in feature_columns:
        column_slug = column.lower().replace("-", "_")
        if slug in column_slug:
            matches.add(column)
    return matches


# -- Singleton helpers ----------------------------------------------------------------

_repo_singleton: Optional[FeatureAnalysisRepository] = None
_repo_lock = Lock()


def default_feature_analysis_path() -> Path:
    override = os.getenv("AI_FEATURE_ANALYSIS_PATH")
    return Path(override).expanduser() if override else _DEFAULT_ANALYSIS_PATH


def default_training_report_path() -> Path:
    override = os.getenv("AI_TRAINING_REPORT_PATH")
    return Path(override).expanduser() if override else _DEFAULT_TRAINING_REPORT_PATH


def get_feature_analysis_repository() -> FeatureAnalysisRepository:
    global _repo_singleton
    with _repo_lock:
        if _repo_singleton is None:
            _repo_singleton = FeatureAnalysisRepository.from_env()
        return _repo_singleton


def reset_feature_analysis_repository() -> None:
    global _repo_singleton
    with _repo_lock:
        _repo_singleton = None


@lru_cache(maxsize=1)
def get_indicator_combination_recommender() -> IndicatorCombinationRecommender:
    return IndicatorCombinationRecommender(get_feature_analysis_repository())


@lru_cache(maxsize=1)
def get_meta_evaluator() -> MetaEvaluator:
    return MetaEvaluator(get_feature_analysis_repository())


@lru_cache(maxsize=1)
def get_explainability_engine() -> ExplainabilityEngine:
    return ExplainabilityEngine(get_feature_analysis_repository())


def reset_insight_singletons() -> None:
    reset_feature_analysis_repository()
    get_indicator_combination_recommender.cache_clear()
    get_meta_evaluator.cache_clear()
    get_explainability_engine.cache_clear()
