# Wanger Exchange

A compliance-first, multi-country cryptocurrency exchange platform foundation.

> **Development status:** pre-launch engineering only. This repository is not an offer of financial services and is not authorized to accept customer funds, custody real assets, or execute live trades. All trading and wallet flows are test-only until the required legal, regulatory, security, and operational approvals are independently verified.

## Product direction

- **Market:** cryptocurrency spot exchange foundation
- **Scope:** multi-country architecture with explicit jurisdiction activation gates
- **Custody:** hybrid custody architecture (self-custody and controlled custody paths are designed separately)
- **Default mode:** sandbox / simulation only
- **Source of truth:** this Git repository

## Architecture principles

1. Compliance and jurisdiction policy are enforced server-side, not hidden in the UI.
2. No country is enabled by default for production services.
3. Ledger entries are immutable, balanced, and double-entry.
4. Matching is deterministic and isolated from wallet and ledger mutation.
5. External chain integrations are adapters; chain-specific code never becomes the source of accounting truth.
6. Secrets are injected at runtime and never committed.
7. Every privileged action is authenticated, authorized, auditable, and rate-limited.
8. Fail closed when compliance, risk, or jurisdiction decisions are unavailable.

## Initial stack

- API: Python 3.12, FastAPI, Pydantic
- Matching engine: Go
- Data: PostgreSQL
- Cache / ephemeral coordination: Redis
- Event transport: NATS JetStream (local development profile)
- Local orchestration: Docker Compose
- CI: GitHub Actions

## Repository layout

```text
apps/
  api/                 FastAPI application
services/
  matching-engine/     deterministic sandbox matching engine
packages/
  contracts/           shared API/event contracts (future)
database/
  migrations/          database migrations (future)
docs/
  architecture/        system design and decisions
  compliance/          jurisdiction and launch controls
  security/            security boundaries and threat model
infra/
  docker/              local development infrastructure
tests/
  integration/         cross-service tests (future)
```

## Quick start

Requirements: Docker Compose, Python 3.12+, Go 1.22+.

1. Copy `.env.example` to `.env` and replace local-only values.
2. Start dependencies: `docker compose up -d postgres redis nats`.
3. Start the API: `cd apps/api && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]' && uvicorn app.main:app --reload`.
4. Run API tests: `cd apps/api && pytest`.
5. Run matching engine tests: `cd services/matching-engine && go test ./...`.

The API health endpoint is `GET /health`. It does not imply production readiness.

## Safety and launch gates

Production launch is intentionally blocked until all of the following are completed and approved:

- jurisdiction-by-jurisdiction legal assessment and required registrations/licences;
- documented AML/CFT, sanctions, KYC, consumer-protection, privacy, and reporting controls;
- custody design review, key-management controls, independent security assessment, and recovery exercises;
- ledger reconciliation, proof and safeguarding controls where applicable;
- market-abuse monitoring, risk limits, incident response, and operational staffing;
- independent penetration testing and a signed production-readiness decision.

No production country is enabled by default. See [compliance launch gates](docs/compliance/launch-gates.md).

## Security reporting

Do not publish vulnerabilities, credentials, private keys, customer data, or production configuration in issues. Until a private security contact is configured, report no sensitive details publicly. See [security policy](SECURITY.md).

## License

No open-source license has been selected yet. Unless and until a license is added, standard copyright restrictions apply.
