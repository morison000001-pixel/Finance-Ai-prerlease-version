compose-up:
	docker compose -f docker-compose.orchestrator.yml up -d

compose-down:
	docker compose -f docker-compose.orchestrator.yml down

compose-logs:
	docker compose -f docker-compose.orchestrator.yml logs -f orchestrator-api event-worker
