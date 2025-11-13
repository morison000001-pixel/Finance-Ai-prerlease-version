# Architecture Overview

## System Design

Finance-AI is an event-driven trading intelligence framework that combines natural language understanding, backtesting engines, machine learning filters, and compliance guardrails into a cohesive platform.

```
┌─────────────────┐
│   UI Layer      │
│ (React/Vite)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Orchestrator   │◄──────────────┐
│   (Python)      │                │
└────────┬────────┘                │
         │                         │
         ├──────────┬──────────────┤
         ▼          ▼              ▼
┌──────────┐  ┌──────────┐  ┌──────────┐
│ TA4J     │  │   ML     │  │  Event   │
│ Service  │  │ Pipeline │  │   Bus    │
│ (Java)   │  │ (Python) │  │ (Redis)  │
└──────────┘  └──────────┘  └──────────┘
```

## Core Components

### 1. Orchestrator (Python)
**Location**: `orchestrator/`

The orchestrator acts as the central coordinator:
- Parses natural language prompts (multilingual)
- Routes intents to appropriate handlers
- Builds execution plans with guardrail validation
- Coordinates with TA4J service and ML pipeline
- Publishes events to Redis Streams
- Tracks behavior and psychology metrics

**Key Modules**:
- `plan_builder.py` - Constructs executable trading plans
- `executor.py` - Executes plans with timeout/rollback support
- `guardrails.py` - Enforces compliance policies
- `intent_router.py` - Routes prompts to handlers
- `strategy_compiler.py` - Compiles strategies from specifications

### 2. TA4J Integration (Java)
**Location**: `ta4j-core/`, `ta4j-examples/`, `ta4j-service/`

Forked and extended version of the TA4J backtesting engine:
- 50+ technical indicators
- Strategy templates (RSI, SMA Cross, Bollinger, etc.)
- Rich trade logging and CSV exports
- REST service wrapper (`ta4j-service`)
- ML filter integration hooks

**Features**:
- Historical backtesting with detailed metrics
- Real-time signal generation
- Customizable indicator parameters
- Performance analytics (win rate, expectancy, drawdown)

### 3. ML Pipeline (Python)
**Location**: `ml/`, `analytics/`

Machine learning components for trade filtering and feature analysis:
- XGBoost classifier for trade approval
- Sequence models for time-series prediction
- Feature engineering and extraction
- Model evaluation and visualization
- Feature store (DuckDB-backed)

### 4. Event Bus (Redis Streams)
**Location**: `orchestrator/event_bus.py`, `orchestrator/event_stream.py`

Asynchronous event-driven architecture:
- Signal execution events
- Dataset request events
- Backtest request events
- Background worker coordination

### 5. Frontend UI
**Location**: `trading-copilot-ui/`

React-based conversational interface:
- Multi-provider chat (Mock, LLM, Backend)
- Guardrail compliance UI
- Psychology dashboard
- Technical analysis cards
- Market pulse indicators

## Data Flow

### Typical Request Flow

1. **User Input** → UI sends prompt to orchestrator
2. **Intent Recognition** → Orchestrator identifies user intent
3. **Plan Building** → Creates execution plan with parameters
4. **Guardrail Check** → Validates against compliance policies
5. **Execution** → Dispatches to TA4J service or ML pipeline
6. **Event Publishing** → Publishes events for async workers
7. **Response** → Returns structured envelope to UI

### Event-Driven Workflows

```
User Request
    │
    ▼
Orchestrator ──publish──► Redis Streams
                               │
                               ├──► Signal Worker
                               ├──► Dataset Worker
                               └──► Backtest Worker
                                         │
                                         ▼
                                   TA4J Service
                                         │
                                         ▼
                                   Feature Store
                                         │
                                         ▼
                                    Dashboard
```

## Technology Stack

| Layer | Technologies |
|-------|-------------|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS |
| Orchestrator | Python 3.12, FastAPI, Pydantic |
| Backtesting | Java 21, Maven, TA4J |
| ML Pipeline | Python, XGBoost, pandas, scikit-learn |
| Event Bus | Redis Streams |
| Monitoring | Prometheus, custom metrics |
| Database | SQLite (dev), PostgreSQL (prod) |
| Vector Store | pgvector for conversation memory |

## Key Design Principles

1. **Event-Driven**: Asynchronous processing for long-running tasks
2. **Language Agnostic**: Python orchestrator, Java backtesting, JavaScript UI
3. **Pluggable**: Modular design allows custom strategies, indicators, filters
4. **Observable**: Comprehensive logging, metrics, and audit trails
5. **Compliant**: Built-in guardrails for risk management and disclaimers

## Security & Privacy

- API keys stored in environment variables
- Audit logging for all trading actions
- User behavior data encrypted at rest
- Guardrail overrides require explicit acknowledgment
- No hardcoded credentials in codebase

## Deployment Options

1. **Development**: Local setup with Docker Compose
2. **Production**: Kubernetes with separate services
3. **Hybrid**: Orchestrator + TA4J on-premise, UI on CDN

See [DEPLOYMENT.md](deployment.md) for detailed setup instructions.

## Extension Points

### Adding Custom Indicators
See `ta4j-integration/README.md`

### Adding Custom Strategies
See `orchestrator/README.md`

### Training Custom ML Models
See `ml-pipeline/README.md`

### Creating Custom Workers
See `orchestrator/event_worker.py`

## Performance Considerations

- Orchestrator handles 100+ req/sec with caching
- TA4J backtests complete in seconds for typical datasets
- ML inference < 50ms per trade decision
- Redis Streams supports 1M+ events/sec
- Frontend bundle < 500KB gzipped

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md) for guidelines on:
- Code style and conventions
- Testing requirements
- Pull request process
- Architecture decision records (ADRs)
