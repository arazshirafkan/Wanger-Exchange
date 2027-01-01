# Wanger Exchange

A compliance-first, multi-country cryptocurrency exchange engineering foundation.

> **Development status:** pre-launch sandbox only. This repository is not authorized to accept customer funds, custody real assets, or execute live trades. The synthetic credit faucet and all exchange routes are test-only.

## Product direction

- **Market:** cryptocurrency spot trading foundation
- **Scope:** multi-country architecture with jurisdiction-specific production gates
- **Custody:** hybrid custody is a future architecture target; no custody implementation is active
- **Default mode:** sandbox / simulation only
- **Source of truth:** this Git repository

## Implemented foundation

- FastAPI sandbox API with fail-closed shared-key authentication.
- PostgreSQL-backed double-entry ledger with integer minor units and append-only posted entries.
- Sandbox accounts, synthetic test credits, and posted/held/available balance calculations.
- Persistent limit orders, per-market serialized matching, price-time priority, partial fills, and cancellation.
- Atomic trade settlement across base and quote currency ledger accounts.
- Idempotency protection for credits and order submission.
- Append-only security audit events and database-backed request limits per sandbox API key (120 requests/minute by default).
- Sandbox matching is restricted to an explicit market allowlist (BTC-USD by default) and globally serialized for correctness.
- Go in-memory matching-engine prototype, retained as a separate component.
- PostgreSQL migration checks, Python integration tests, Go tests, and GitHub Actions CI.

## Safety boundary

The API hard-codes live trading, customer deposits, custody, and withdrawals to unavailable. The sandbox credit endpoint issues synthetic ledger entries only; it does not represent a bank transfer, blockchain deposit, or real asset.

The shared sandbox key and caller-supplied actor header are for local testing, not production identity or authorization. Do not expose this API publicly. Production authentication, MFA, KYC/AML, fiat rails, chain adapters, custody, withdrawal workflows, and production risk controls are not implemented.

A global product ambition does not authorize operation in every jurisdiction. No production jurisdiction can be enabled through the current API.

## Stack

- API and orchestration: Python 3.12, FastAPI, Pydantic, psycopg 3
- Matching prototype: Go
- Persistence: PostgreSQL 16
- Local infrastructure: Docker Compose, Redis, NATS JetStream
- CI: GitHub Actions

## Repository layout

```text
apps/api/                 FastAPI sandbox API and PostgreSQL workflows
services/matching-engine/ Go in-memory matching prototype
database/migrations/      append-only ledger and exchange schema
database/tests/           PostgreSQL constraint integration checks
docs/architecture/        architecture and ledger invariants
docs/api/                 sandbox API usage
docs/compliance/          jurisdiction and launch gates
docs/security/            threat model and implemented controls
```

## Local setup

Requirements: Docker Compose v2 and Python 3.12+.

1. Copy `.env.example` to `.env`.
2. Set a unique, long `SANDBOX_API_KEY`. Never reuse a production secret.
3. Start the stack: `docker compose up --build -d`.
4. Apply migrations in order:
   ```sh
   docker compose exec -T postgres psql -U wanger -d wanger_exchange < database/migrations/0001_ledger.sql
   docker compose exec -T postgres psql -U wanger -d wanger_exchange < database/migrations/0002_exchange_core.sql
   ```
5. API health: `http://127.0.0.1:8000/health`.
6. Interactive sandbox API docs: `http://127.0.0.1:8000/docs`.

For request examples, amount semantics, and endpoint details, see [Sandbox API documentation](docs/api/sandbox-api.md).

## Tests

```sh
cd apps/api
python -m pip install -e '.[dev]'
python -m pytest
cd ../../services/matching-engine
go test ./...
```

PostgreSQL integration tests require `TEST_DATABASE_URL` and migrations 0001 and 0002 applied. GitHub Actions provisions a disposable PostgreSQL service and runs these tests automatically.

## Production launch gates

Production remains blocked pending jurisdiction-by-jurisdiction legal advice and all required authorizations; AML/CFT, sanctions, KYC, privacy, consumer protection, and reporting controls; custody and key-management design; independent security assessment; reconciliation and operational controls; and a documented production-readiness approval.

See [compliance launch gates](docs/compliance/launch-gates.md) and [security controls](docs/security/sandbox-controls.md).

## Security reporting

Do not publish credentials, private keys, customer data, or sensitive vulnerability details in public issues. See [SECURITY.md](SECURITY.md).

## License

No open-source license has been selected. Standard copyright restrictions apply.
