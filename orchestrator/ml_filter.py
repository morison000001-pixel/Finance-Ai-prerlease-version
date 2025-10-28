"""Utilities for surfacing ML trade filter metadata to orchestrator guardrails."""
from __future__ import annotations

import copy
import json
import math
import os
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Set

from ml.insights import FeatureAnalysisRepository

__all__ = [
    "build_ml_filter_summary",
    "default_model_path",
    "default_threshold",
    "reset_ml_filter_cache",
    "resolve_model_path",
    "threshold_tolerance",
]

_MIN_THRESHOLD = 0.01
_MAX_THRESHOLD = 0.99
_DEFAULT_THRESHOLD = 0.6
_DEFAULT_TOLERANCE = 0.05


def resolve_model_path(path: str | Path | None = None) -> Path:
    raw = path or os.getenv("AI_ML_MODEL_PATH")
    if raw:
        return Path(raw).expanduser()
    return Path("ml/models/solana_scalper_xgb.json")


def default_model_path() -> Path:
    return resolve_model_path()


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def default_threshold() -> float:
    raw = os.getenv("AI_ML_FILTER_THRESHOLD")
    if raw is not None:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = _DEFAULT_THRESHOLD
    else:
        value = _DEFAULT_THRESHOLD
    if math.isnan(value):
        value = _DEFAULT_THRESHOLD
    return _clamp(value, _MIN_THRESHOLD, _MAX_THRESHOLD)


def threshold_tolerance() -> float:
    raw = os.getenv("AI_ML_FILTER_THRESHOLD_TOLERANCE")
    if raw is not None:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = _DEFAULT_TOLERANCE
    else:
        value = _DEFAULT_TOLERANCE
    if math.isnan(value):
        value = _DEFAULT_TOLERANCE
    return _clamp(value, 0.0, 0.3)


@lru_cache(maxsize=1)
def _repository_cache() -> FeatureAnalysisRepository:
    return FeatureAnalysisRepository.from_env()


@lru_cache(maxsize=16)
def _load_model_metadata_cached(path_str: str) -> Dict[str, Any]:
    return _load_model_metadata(Path(path_str))


@lru_cache(maxsize=32)
def _build_ml_filter_summary_cached(threshold: float, model_path_str: str) -> Dict[str, Any]:
    repository = _repository_cache()
    thresholds: Dict[str, float] = {}
    best_subset = repository.best_subset_threshold()
    if best_subset is not None:
        thresholds["best_subset"] = best_subset
    logistic_default = repository.logistic_default_threshold()
    if logistic_default is not None:
        thresholds["logistic_default"] = logistic_default

    recommended = best_subset if best_subset is not None else logistic_default
    training_metrics = repository.training_metrics()
    model_metadata = _load_model_metadata_cached(model_path_str)
    ready = bool(model_metadata.get("exists"))

    summary: Dict[str, Any] = {
        "enabled": True,
        "ready": ready,
        "threshold": threshold,
        "thresholds": thresholds,
        "recommended_threshold": recommended,
        "threshold_tolerance": threshold_tolerance(),
        "model": model_metadata,
        "training_metrics": training_metrics,
    }
    return summary


def build_ml_filter_summary(
    threshold: float | None = None,
    *,
    model_path: str | Path | None = None,
) -> Dict[str, Any]:
    if threshold is None:
        resolved_threshold = default_threshold()
    else:
        try:
            resolved_threshold = _clamp(float(threshold), _MIN_THRESHOLD, _MAX_THRESHOLD)
        except (TypeError, ValueError):
            resolved_threshold = default_threshold()
    resolved_model_path = resolve_model_path(model_path)
    cached = _build_ml_filter_summary_cached(resolved_threshold, str(resolved_model_path))
    # Return a deep copy so callers do not mutate the cached payload.
    return copy.deepcopy(cached)


def reset_ml_filter_cache() -> None:
    _build_ml_filter_summary_cached.cache_clear()
    _load_model_metadata_cached.cache_clear()
    _repository_cache.cache_clear()


def _load_model_metadata(path: Path) -> Dict[str, Any]:
    raw_path = Path(path)
    resolved = raw_path.expanduser()
    resolved_abs = resolved.resolve(strict=False)
    metadata: Dict[str, Any] = {
        "path": str(raw_path),
        "resolved_path": str(resolved_abs),
        "exists": resolved.exists(),
    }

    if not resolved.exists():
        return metadata

    try:
        stat = resolved.stat()
        metadata["size_bytes"] = stat.st_size
        metadata["modified_at"] = datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()
    except OSError:
        pass

    try:
        with resolved.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        metadata["error"] = f"Failed to load ML model: {exc}"
        return metadata

    trees, feature_indices = _extract_model_structure(payload)
    metadata["trees"] = trees
    metadata["feature_count"] = len(feature_indices)
    if feature_indices:
        sorted_indices = sorted(feature_indices)
        metadata["feature_indices_sample"] = sorted_indices[:32]
        metadata["max_feature_index"] = sorted_indices[-1]
    base_score, base_probability = _extract_base_score(payload)
    if base_score is not None:
        metadata["base_score"] = base_score
        metadata["base_probability"] = base_probability
    return metadata


def _extract_model_structure(payload: Dict[str, Any]) -> tuple[int, Set[int]]:
    learner = payload.get("learner")
    if not isinstance(learner, dict):
        return 0, set()
    gradient_booster = learner.get("gradient_booster")
    if not isinstance(gradient_booster, dict):
        return 0, set()
    model = gradient_booster.get("model")
    if not isinstance(model, dict):
        return 0, set()
    trees_array = model.get("trees")
    if not isinstance(trees_array, list):
        return 0, set()

    feature_indices: Set[int] = set()
    tree_count = 0
    for tree in trees_array:
        if not isinstance(tree, dict):
            continue
        tree_count += 1
        structure = tree.get("tree_structure")
        if isinstance(structure, dict):
            _collect_features_from_structure(structure, feature_indices)
        else:
            _collect_features_from_arrays(tree, feature_indices)
    return tree_count, feature_indices


def _collect_features_from_structure(node: Dict[str, Any], acc: Set[int]) -> None:
    split = node.get("split")
    if isinstance(split, str):
        feature_index = _parse_feature_index(split)
        if feature_index is not None:
            acc.add(feature_index)
    for child in node.get("children", []) or []:
        if isinstance(child, dict):
            _collect_features_from_structure(child, acc)


def _collect_features_from_arrays(tree: Dict[str, Any], acc: Set[int]) -> None:
    indices = tree.get("split_indices")
    if isinstance(indices, Iterable) and not isinstance(indices, (str, bytes)):
        for item in indices:
            try:
                acc.add(int(item))
            except (TypeError, ValueError):
                continue


def _parse_feature_index(split: str) -> Optional[int]:
    split = split.strip()
    if split.startswith("f"):
        try:
            return int(split[1:])
        except ValueError:
            return None
    return None


def _extract_base_score(payload: Dict[str, Any]) -> tuple[Optional[float], Optional[float]]:
    learner = payload.get("learner")
    if not isinstance(learner, dict):
        return None, None
    attributes = learner.get("attributes")
    if not isinstance(attributes, dict):
        return None, None

    base_score: Optional[float] = None
    base_raw = attributes.get("base_score")
    if base_raw is not None:
        try:
            base_value = float(base_raw)
            if 0.0 < base_value < 1.0:
                base_score = math.log(base_value / (1.0 - base_value))
            else:
                base_score = base_value
        except (TypeError, ValueError):
            base_score = None

    bias_raw = attributes.get("global_bias")
    if bias_raw is not None:
        try:
            bias_value = float(bias_raw)
        except (TypeError, ValueError):
            bias_value = 0.0
        base_score = (base_score or 0.0) + bias_value

    if base_score is None:
        return None, None
    base_probability = 1.0 / (1.0 + math.exp(-base_score))
    return base_score, base_probability
