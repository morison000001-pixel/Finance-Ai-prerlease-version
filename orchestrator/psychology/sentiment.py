"""Lightweight sentiment labelling for bilingual (FA/EN) chat messages.

This module deliberately keeps dependencies minimal—`vaderSentiment` handles
English out of the box, while a small keyword heuristic covers Persian terms.
Future iterations can swap in a multilingual transformer without changing the
API surface.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_ANALYZER = SentimentIntensityAnalyzer()

# Map of lowercase Persian keywords to sentiment polarities.
_PERSIAN_KEYWORDS: Dict[str, float] = {
    "ترس": -0.8,
    "میترسم": -0.6,
    "ناراحت": -0.7,
    "عصبی": -0.6,
    "ضرر": -0.7,
    "فروش": -0.2,
    "بد": -0.4,
    "خوب": 0.4,
    "سود": 0.6,
    "موفق": 0.5,
    "اشتیاق": 0.5,
    "هیجان": 0.3,
    "حریص": -0.2,
    "طمع": -0.3,
    "امیدوار": 0.4,
    "استرس": -0.6,
    "جبران": 0.1,
}


@dataclass(slots=True)
class SentimentLabel:
    score: float  # -1..1
    label: str  # NEGATIVE, NEUTRAL, POSITIVE


def _lookup_persian_score(text: str) -> float:
    lowered = text.lower()
    score = 0.0
    matches = 0
    for keyword, weight in _PERSIAN_KEYWORDS.items():
        if keyword in lowered:
            score += weight
            matches += 1
    if matches == 0:
        return 0.0
    return max(-1.0, min(1.0, score / matches))


def classify_sentiment(text: str) -> SentimentLabel:
    """Return a lightweight sentiment label for the supplied message."""

    english_score = _ANALYZER.polarity_scores(text)["compound"]
    persian_score = _lookup_persian_score(text)

    # Weight Persian heuristic a bit more for bilingual text where VADER lacks coverage.
    blended = (english_score * 0.4) + (persian_score * 0.6)
    if blended >= 0.25:
        label = "POSITIVE"
    elif blended <= -0.25:
        label = "NEGATIVE"
    else:
        label = "NEUTRAL"
    return SentimentLabel(score=blended, label=label)