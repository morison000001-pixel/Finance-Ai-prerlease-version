# Finance-AI Release Notes – Public Snapshot

## Overview
- **Version:** v2025.11-pre
- **Release Date:** 2025-11-13
- **Highlights:**
  - Finalised the bilingual Copilot UI rebrand with shared English/Farsi component library and compliance guardrail surfaces.
  - Added `scripts/prepare_public_release.py` to automate sanitised exports into `dist/public/`.
  - Hardened the LLM client so local builds fall back to deterministic mock responses when `VITE_LLM_API_KEY` is absent.
  - Bumped the UI package to `0.1.0-pre.0` to reflect the pre-release snapshot.
  - Shipped new governance docs (`docs/public-release-plan.md`, `docs/THIRD_PARTY_NOTICES.md`) to guide open-source distribution and licensing acknowledgements.
  - Audited the UI bundle to ensure `.env` samples, analytics helpers, and market-data scaffolding remain safe for public distribution.

## What’s Included
- ✅ Copilot UI (English) – `trading-copilot-ui/`
- ✅ Copilot UI (Farsi prototype) – `trading-copilot-ui/copilot-prototype/`
- ✅ Documentation – `docs/`, `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `docs/THIRD_PARTY_NOTICES.md`
- ✅ Analytics helpers – `analytics/`
- ✅ Market data scaffolding – `market_data/`
- ❌ Excluded: orchestrator, ml, data caches, proprietary assets

## Dependency Audit
- `npm audit --production` (2025-11-13) → **0 vulnerabilities** detected.
- `npx license-checker --production --summary` (2025-11-13) → MIT (25), Apache-2.0 (6), BSD-3-Clause (1), BSD-2-Clause (1), UNLICENSED (1).
- Two moderate dev-only advisories remain (transitive via legacy tooling). They will be addressed when upgrading the ESLint/TypeScript toolchain in the next sprint.

## Testing
- `npm run lint:types` → ✅
- `npm run lint` → ✅ *(TypeScript 5.8 warning from `@typescript-eslint` noted; no rule violations.)*
- `npm run test:ci` → ✅ *(Vitest suites succeed; emits expected warnings when `VITE_LLM_API_KEY` is unset in test mocks.)*
- `npm run analyze` → ✅ *(Generated bundle plus treemap report in `trading-copilot-ui/dist/`.)*
- `npm run test:e2e` → ✅ *(Playwright smoke journey passes after installing browsers; logs a nested button warning to address later.)*

## Known Limitations
- Public bundle intentionally omits orchestrator, ML training code, and cached datasets; features that depend on those components are stubbed in the UI.
- Playwright smoke tests require manual browser installation in clean environments.
- `.env.example` only contains placeholders; production deployments must provide compliant API endpoints and keys before enabling hosted LLM calls.

## Upgrade Notes
- Regenerate `dist/public/` via `python scripts/prepare_public_release.py --output dist/public` whenever private branches diverge.
- Refresh Playwright assets (`npx playwright install --with-deps`) before executing the e2e suite locally or in CI.
- Update environment variables (`VITE_LLM_API_KEY`, analytics endpoints, feature toggle flags) to match your deployment before building production bundles.

## Credits
- Maintainers: Finance-AI core team (morison000001-pixel et al.)
- Automation & release support: GitHub Copilot (GPT-5-Codex)
