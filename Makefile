.PHONY: infra-up infra-down api-install api-test engine-test test
infra-up:
	docker compose up -d postgres redis nats
infra-down:
	docker compose down
api-install:
	cd apps/api && python -m pip install -e '.[dev]'
api-test:
	cd apps/api && python -m pytest
engine-test:
	cd services/matching-engine && go test ./...
test: api-test engine-test
