# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY orchestrator/requirements.txt ./orchestrator/requirements.txt
RUN python -m pip install --upgrade pip \
    && pip install --no-cache-dir -r orchestrator/requirements.txt

COPY orchestrator ./orchestrator
COPY analytics ./analytics
COPY ml ./ml
COPY market_data ./market_data

EXPOSE 8080

CMD ["uvicorn", "orchestrator.conversation.api:app", "--host", "0.0.0.0", "--port", "8080"]
