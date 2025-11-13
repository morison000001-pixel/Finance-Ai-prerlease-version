<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://github.com/user-attachments/assets/0aa67016-6eaf-458a-adb2-6e31a0763ed6" />
</div>

# Finance AI Copilot (UI Prototype)

This package contains the React/Vite prototype front-end for our finance copilot experience. It can speak to either a mock sandbox, a generic cloud LLM provider, or the orchestrator backend, surfaces guardrail status, and enforces the compliance acknowledgement flow added in Phase 5.

## Key Features

- Multi-provider chat pipeline (mock, cloud LLM prototype, orchestrator backend) with persona and execution flags.
- Guardrail dashboard card with acknowledgement + override trigger wired to `/v1/guardrail/*` endpoints.
- Compliance banner that blocks live execution until backend disclaimers are accepted, plus inline warning/error callouts per bot message.
- Rich bot responses with plan metrics, market/psychology cards, fusion signals, and downloadable artifacts.
- Technical dashboard mock with toggleable overlays and guardrail event timeline.
- Lazy-loaded analytics/download cards keep the guardrail compliance panel responsive while trimming the main bundle.
- Screen-reader friendly guardrail history with ARIA live regions, labelled timelines, and override state announcements.

## Compliance Banner Behaviour

The chat interface elevates guardrail disclaimers through a dedicated banner that blocks risky executions until the user acknowledges the current policy text. The banner presents distinct visual states and copy for Persian (RTL) and English readers and announces every transition to assistive technology via ARIA live regions.

- **Warning:** surfaced whenever the backend requires a fresh acknowledgement. Action buttons stay disabled and the guardrail card mirrors that status.
- **Error:** network or policy rejections render a red banner with remediation guidance; once the backend clears, the banner automatically downgrades to the warning/ready state.
- **Cooldown:** when strategy cooldowns trigger, the banner links to the guardrail history timeline so operators can audit the blocking events.

> ℹ️  Use `npm run test -- GuardrailCard` to verify the ARIA wiring and label propagation for the acknowledgement flows.

## Getting Started

**Prerequisites:** Node.js ≥ 20, npm ≥ 10

1. Install dependencies:
   ```bash
   npm install
   ```
2. Copy `.env.example` to `.env.local` (for development) or `.env.production` and set:
   ```
   VITE_API_BASE_URL=https://<orchestrator-host>/api
   VITE_LLM_API_KEY=<optional-llm-key>
   VITE_LLM_MODEL=<optional-model-id>
   ```
   When `VITE_API_BASE_URL` is missing, the backend provider stays disabled. When `VITE_LLM_API_KEY` is omitted the hosted LLM provider remains mocked. If `VITE_LLM_MODEL` is not set the default sandbox model is used.
3. Start the local dev server:
   ```bash
   npm run dev
   ```
   > ℹ️  For Playwright smoke tests run `npx playwright install` once to download the browser binaries.

## Useful Scripts

- `npm run lint` – Run type-checking and ESLint (`npm run lint:types && npm run lint:eslint`).
- `npm run lint:types` – Type-check the project via `tsc --noEmit`.
- `npm run lint:eslint` – Lint the codebase with ESLint and `@typescript-eslint` using zero-warning budget.
- `npm run test` – Execute Vitest (JS DOM) unit and snapshot tests in watch mode.
- `npm run test:ci` – Run Vitest once (used by CI).
- `npm run test:coverage` – Run Vitest with coverage reporting enabled.
- `npm run test:e2e` – Execute Playwright smoke tests (requires `npx playwright install`).
- `npm run analyze` – Build the production bundle and emit `dist/bundle-report.html/json` via rollup visualizer.
- `npm run build` – Produce a production build (runs full type-check).
- `npm run preview` – Preview the production build locally.

## Project Structure

- `components/` – Presentational building blocks (chat cards, dashboards, icons). Tests live under `components/__tests__` with Vitest snapshots.
- `contexts/` – React context that centralises conversation state.
- `mocks/` – Deterministic mock generators for chat replies and dashboards.
- `services/` – API adapters (currently cloud LLM prototype).
- `index.css` – Tailwind entry and shared styling (RTL + fonts).

## Quality & CI

- Frontend lint + test pipeline lives in `.github/workflows/frontend-ci.yml` and runs on both pushes and PRs touching `trading-copilot-ui/**`.
- CI publishes bundle analysis artifacts (`bundle-report.html` + `bundle-report.json`) for drift tracking.
- Playwright end-to-end smoke tests run headless in CI with HTML reports under `playwright-report/`.
- `npm audit` currently reports moderate `esbuild` advisories (via Vite/Vitest); track the upstream Vitest 3.x upgrade to remediate as soon as feasible.

## Styling

Tailwind CSS is configured locally (see `tailwind.config.js` and `postcss.config.js`). Run `npm run build` or the dev server once to generate the compiled CSS.
