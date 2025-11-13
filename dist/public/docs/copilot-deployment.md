# Finance AI Copilot Deployment Guide

This document covers the deployment process for the React/Vite frontend that powers the copilot experience located under `trading-copilot-ui/`.

## 1. Prerequisites

- Node.js 20.x and npm 10.x
- Access to the orchestrator backend API endpoint
- Valid API credentials for optional cloud LLM integration (if enabled)
- A static hosting target (e.g., Vercel, Netlify, Azure Static Web Apps, or an S3/CloudFront pair)

## 2. Required Environment Variables

Create a `.env.production` file inside `trading-copilot-ui/` with the following entries:

```
VITE_API_BASE_URL=https://<backend-host>/api
VITE_LLM_API_KEY=<optional-llm-api-key>
VITE_LLM_MODEL=<optional-model-id>
```

- `VITE_API_BASE_URL` must point to the Phase 4 orchestrator deployment.
- `VITE_LLM_API_KEY` is only necessary when the hosted LLM provider is enabled.
- `VITE_LLM_MODEL` lets you override the default sandbox model identifier.
- Optionally configure market pulse caching via `AI_MARKET_PULSE_CACHE_TTL_MINUTES` (minutes) and `AI_MARKET_PULSE_CACHE_PATH` to align frontend expectations with backend freshness.

## 3. Install & Build

```powershell
cd "c:\path\to\finance-AI-\trading-copilot-ui"
npm ci
npm run lint
npm run test:ci
npm run build
```

Successful completion generates static assets inside the `dist/` folder.

## 4. Smoke Test Locally

```powershell
npm run preview -- --host 0.0.0.0 --port 4173
```

Open `http://localhost:4173` to verify core flows: authentication (if applicable), chat interactions, guardrail acknowledgements, and disclaimer gating.

## 5. Deploy

### Static Hosts (Netlify, Vercel, Azure Static Web Apps)

- Upload the `dist/` directory output.
- Configure build command `npm run build` and publish directory `dist`.
- Inject environment variables via the vendor UI or secrets manager.

### Custom CDN / Object Storage

- Sync the `dist/` directory to your bucket.
- Set the entry point (`index.html`) as the default document and enable SPA fallback if supported.

### Containerized Serving (Optional)

Create a lightweight Node-based image to serve the static bundle via `serve` or `nginx`:

```dockerfile
FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:stable-alpine
COPY --from=build /app/dist /usr/share/nginx/html
```

Expose port 80 and deploy the container via your orchestrator of choice.

## 6. Post-Deployment Checklist

- Confirm API calls reach the orchestrator and return 2xx responses.
- Validate guardrail status updates, cooldown enforcement, and disclaimer prompts.
- Monitor browser console for warnings or network errors.
- Update `docs/copilot-deployment.md` with any environment-specific notes discovered during rollout.
