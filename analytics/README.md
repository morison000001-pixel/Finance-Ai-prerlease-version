# Analytics Module Overview

The `analytics/` package provides supporting analysis utilities that help the wider
platform interpret model outputs, run controlled parameter sweeps, and export
presentation-ready charts. The code that handles proprietary scoring logic lives in
the private research vault; this directory exposes lightweight harnesses so
contributors can prototype safely.

## Subpackages

- `chart_export.py` – Helpers for turning curated analytics results into shareable
  SVG/HTML assets. The defaults use synthetic data so core rendering logic can be
tested without disclosing real trades.
- `feature_store.py` – Facade over the feature store, including schema discovery and
  retrieval helpers. All sensitive feature definitions are injected via environment
  configuration.
- `parameter_sweep.py` – Utilities for batch-running configurable experiments. The
  public version only supports mock adapters; connect it to the private services once
  you have the appropriate credentials.
- `tests/` – Sample unit tests that document expected behaviour for the public
  surface area.

## Collaboration Tips

1. Never store proprietary datasets in this repository. Use the detached storage
   buckets referenced in the internal `data-handbook.md`.
2. When proposing changes, focus on abstractions (for example, "volatility feature"
   instead of mentioning the exact formula).
3. Pair with an analytics maintainer before altering the feature store interfaces so
   instrumentation and privacy rules stay intact.

For deep dives, reach out to `analytics@finance-ai.team` and request the restricted
playbooks under NDA.
