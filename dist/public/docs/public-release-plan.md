# Public Release Plan

This guide captures the minimum work required to publish a safe, open-source snapshot of the Finance-AI stack without exposing proprietary execution logic or data. Follow the checklist before pushing a public branch or artifact.

## Release Scope

| Component | Directory | Release Status | Notes |
|-----------|-----------|----------------|-------|
| Copilot UI (English) | `trading-copilot-ui/` | ✅ Include | Provider-agnostic, all Gemini references removed. Verify `.env.example` values are neutral before release. |
| Copilot UI (Farsi prototype) | `trading-copilot-ui/copilot-prototype/` | ⚠️ Optional | Ship only if Farsi demo is desired. Confirm copy remains neutral and synthetic data is used. |
| Documentation | `docs/`, `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` | ✅ Include | Ensure diagrams or appendices do not reveal internal endpoints or policy thresholds. Include `docs/THIRD_PARTY_NOTICES.md` in the bundle. |
| Analytics helpers | `analytics/` | ✅ Include | Contains mock-friendly utilities. Keep real datasets out of `analytics/tests/`. |
| Market data scaffolding | `market_data/` | ✅ Include | Safe abstractions. Do **not** publish `data/` or any real exports. |
| Orchestrator core | `orchestrator/` | 🚫 Exclude | Proprietary planning/guardrail logic. Share only the README already redacted. |
| Machine learning models | `ml/` | 🚫 Exclude | Contains feature engineering and training code. Share README only. |
| Java TA4J fork | `ta4j-*` | ⚠️ Optional | Upstream fork with customizations. Audit TODO comments and remove sensitive ML references before publishing. |
| Tests | `tests/` | ✅ Include (partial) | Keep integration tests that do not depend on private services. Remove or redact anything that talks to production endpoints. |
| Data & caches | `data/`, `market-data/`, `solana-datasets/` | 🚫 Exclude | Internal caches/logs. These directories are git-ignored; double-check before packaging. |

## Pre-Release Checklist

1. **Redact secrets**
   - Search for `API_KEY`, `SECRET`, `TOKEN`, or any hard-coded credentials.
   - Confirm `.env*` files are absent or contain placeholder values only.
2. **Sanitize documentation**
   - Ensure screenshots, GIFs, and diagrams can be shared publicly.
   - Remove names of private partners, datasets, or policy numbers.
3. **Audit dependencies**
   - Run `npm run lint:types`, `npm run test:ci`, and `npm run analyze` inside `trading-copilot-ui/`.
   - Execute `npm audit --production` and capture advisories in release notes.
   - Install Playwright browsers once per environment (`npx playwright install --with-deps`) and run `npm run test:e2e`; expect a warning about missing `VITE_LLM_API_KEY`, but the UI now falls back to mock responses.
   - Review `docs/THIRD_PARTY_NOTICES.md` and update if dependencies change.
4. **Run the release script**
   - `python scripts/prepare_public_release.py --output dist/public-snapshot`
   - Inspect the generated tree to confirm only approved files are present.
5. **License compliance**
   - Run `npx license-checker --production --summary` (and `--json` if you need an archive) inside `trading-copilot-ui/`.
   - Confirm every listed dependency appears in `docs/THIRD_PARTY_NOTICES.md` with correct license metadata.
   - Record the output snapshot alongside release notes.
6. **Final review**
   - Re-run `python scripts/prepare_public_release.py --output dist/public --force` and inspect the tree manually.
7. **Tag + publish**
   - Create a release branch (e.g., `public/v1.0.0`), tag it, and push the sanitized tree.

## Files that Must Stay Private

- `orchestrator/**/*.py` (except the redacted README)
- `ml/**/*.py` and `ml/models/**`
- `market-data/` raw exports
- Any experimental notebooks or datasets under `data/`
- Internal playbooks or runbooks not explicitly marked for public sharing

## Deliverables

- Sanitized source tree (created by the release script)
- Release notes summarising scope, known limitations, and dependency versions
- Optional demo video or screenshots hosted separately

For questions or edge cases, contact the maintainers via `release@finance-ai.team` prior to publishing.
