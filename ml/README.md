# Machine Learning Overview

The `ml/` directory contains the proprietary machine learning stack that supports
signal vetting, risk scoring, and behavioural insights. The public repository only
exposes lightweight harnesses and test data; core feature engineering, model
hyperparameters, and deployment recipes are kept in the private research vault.

## What Lives Here

- **Pipelines**: Entry points that orchestrate feature extraction, model training,
  and evaluation. Each script uses dependency inversion so sensitive logic can be
  injected at runtime.
- **Models**: Placeholder artifacts and interfaces for boosted trees, sequence
  models, and reinforcement learning agents. Production models are distributed via
  the secure artifact registry.
- **Utilities**: Shared helpers for dataset audit, chart generation, and experiment
  tracking. Behaviour mirrors production tooling without disclosing trade secrets.

## Collaboration Guardrails

- Avoid committing exported datasets or real trading logs. Use the synthetic samples
  under `sample_dataset.csv` for demonstrations.
- Keep proprietary feature lists, threshold tables, and evaluation notebooks in the
  encrypted research workspace. Reference them here as needed without sharing raw
  content.
- When opening issues or pull requests, speak in terms of abstractions (for example,
  “sequence encoder” instead of the specific architecture name).

## Getting Ready to Contribute

1. Request ML vault access (`ml@finance-ai.team`) to obtain the private configuration
   bundle and dataset pointers.
2. Create a Python 3.12 environment and install the public requirements:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Sync with an ML maintainer before running large-scale experiments so we can align
   on evaluation protocols and guardrail expectations.

## Reference Materials

- High-level architecture: `docs/ARCHITECTURE.md`
- Event payload contracts: `docs/indicator-api-contract.md`
- Experiment tracking SOP: shared via the ML vault under `playbooks/experiments.md`

For deeper documentation (feature catalogs, model cards, drift monitoring), contact the
ML steering group. Those files are distributed on a need-to-know basis under NDA.
