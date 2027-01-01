# ADR 0003: Matching-engine boundary and concurrency validation

- **Status:** Accepted for sandbox engineering
- **Date:** 2027-01-01

## Context

The repository currently contains two different execution paths:
- The Go service is an in-memory matching prototype.
- The Python API owns durable PostgreSQL orders, holds, trades, and atomic double-entry settlement.

Running the Go HTTP service beside the Python API does not integrate them. A remote call between the two would create a dangerous split-brain boundary unless order-book state, idempotency, sequencing, failure recovery, and settlement commit semantics were designed first.

## Decision

1. PostgreSQL remains the only durable source of truth for the current sandbox.
2. The Go engine is validated as a deterministic matching component, but it is not advertised as the active matching service.
3. The Python/PostgreSQL sandbox path remains authoritative until a versioned matching contract and transactional persistence adapter are implemented and tested.
4. Matching requests must carry a stable market, order ID, sequence/time priority, integer price/quantity, and idempotency identity.
5. A matching result must be reproducible from the committed order-book state and must not itself post ledger entries.
6. The next integration design must compare a Go library inside one orchestration service, a durable ordered event stream with outbox/inbox, and a Go service owning both book persistence and transaction coordination.
7. Do not introduce a network hop solely to claim that Go has been integrated.

## Concurrency and performance gates

Before replacing the global PostgreSQL serialization lock:
- Define one deterministic lock order for market, account, order, and hold rows.
- Prove that two-market and cross-market account activity cannot deadlock or overspend.
- Add concurrent buy/sell, cancellation-vs-fill, duplicate-idempotency, and account-contention tests.
- Run stress tests against PostgreSQL, not only an in-memory benchmark.
- Record throughput, p50/p95/p99 latency, lock wait time, deadlocks, and invariant failures.
- Keep the global lock as the safe fallback until all gates pass.

## Explicit non-goals

This ADR does not enable live trading, external assets, customer funds, deposits, withdrawals, custody, or production matching.
