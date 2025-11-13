# Finance-AI Release Notes Template

## Overview
- **Version:** vX.Y.Z
- **Release Date:** YYYY-MM-DD
- **Highlights:**
  - Bullet point summary of major changes
  - ...

## What’s Included
- ✅ Copilot UI (English) – `trading-copilot-ui/`
- ✅ Copilot UI (Farsi prototype) – `trading-copilot-ui/copilot-prototype/` (if shipped)
- ✅ Documentation – `docs/`, `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `docs/THIRD_PARTY_NOTICES.md`
- ✅ Analytics helpers – `analytics/`
- ✅ Market data scaffolding – `market_data/`
- ❌ Excluded: orchestrator, ml, data caches, proprietary assets

## Dependency Audit
- `npm audit --production` summary (list critical/high advisories and mitigation plan)
- Any manual overrides or patches applied

## Testing
- `npm run lint:types`
- `npm run lint`
- `npm run test:ci`
- `npm run analyze`
- Playwright smoke tests (`npm run test:e2e`)
- Manual QA checklist (if applicable)

## Known Limitations
- Itemise any deferred tasks, TODOs, or warnings users should know

## Upgrade Notes
- Steps required when upgrading from previous release (config changes, migrations, etc.)

## Credits
- Contributors and reviewers for this release
