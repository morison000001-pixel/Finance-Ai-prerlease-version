# Orchestrator Overview

The orchestrator is the control plane for Finance-AI. It interprets user intent, plans
the work that must happen across services, enforces policy guardrails, and emits the
telemetry that keeps downstream systems in sync. This document gives a high-level
orientation so new collaborators can understand the moving parts without exposing
implementation details.

## Responsibilities

- Translate natural language requests into typed intents and execution plans
- Validate every plan against compliance and risk guardrails before dispatch
- Coordinate calls into the Java backtesting service, the ML scoring layer, and any
  live data providers
- Publish structured events so workers, dashboards, and audit processes stay aligned
- Track behavior, psychology, and market telemetry for post-trade analytics

## Module Map

| File | Purpose |
|------|---------|
| `intent_router.py` | Normalizes multilingual prompts into canonical intents |
| `plan_builder.py` | Projects intents into multi-step plans with guardrail annotations |
| `executor.py` | Manages synchronous plan execution with retry and timeout policies |
| `guardrails.py` | Central policy enforcement and override workflow |
| `event_stream.py` | Thin wrapper around the event bus for publishing and consuming |
| `coach_*.py` | Behavioural insights, follow ups, and psychology prompts |

Each module is deliberately small; deeper implementation notes live in the internal
runbook (request access from the maintainers).

## Integration Points

- **Java TA4J service**: Receives orchestration payloads for historical analysis and
  streams artifacts back to the platform.
- **ML pipeline**: Scores candidate trades and enriches the planner with predictive
  features.
- **Event bus**: Redis Streams in development, pluggable for production needs.
- **UI**: Consumes the structured envelope produced by the orchestrator and surfaces
  guardrail status to end users.

All outbound and inbound contracts are documented in `docs/indicator-api-contract.md`
and the private protocol appendix.

## Getting Started (Contributors)

1. **Access**: Request orchestrator credentials and environment files from
   `core@finance-ai.team`. The repository does not ship secrets or production
   endpoints.
2. **Environment**: Use Python 3.12+ and install the minimal tools listed in
   `requirements.txt`. Optional services (Redis, Postgres, TA4J) can be launched via
   the shared Docker Compose profiles once access is granted.
3. **Read**: Start with `docs/ARCHITECTURE.md` for system context, then review the
   inline docstrings in each module. The detailed decision logs live in the internal
   notion space.
4. **Pairing**: Schedule an onboarding session if you plan to touch routing, guardrail,
   or execution code so we can walk through the invariants together.

> We intentionally omit concrete prompts, API payloads, and policy thresholds here.
> The maintainers will share those details after verifying the collaboration scope.

## Support & Questions

- **Maintainers**: reach out in the private Slack channel `#orchestrator-core` or email
  `core@finance-ai.team`.
- **Security**: report any suspected leaks or policy bypasses to
  `security@finance-ai.team`.
- **Ideas**: propose enhancements through GitHub Issues using the `orchestrator` label;
  the triage team meets weekly.

If you need the deep dive runbooks or simulation data, file a request with the sponsor
liaison so we can share the materials under NDA.
