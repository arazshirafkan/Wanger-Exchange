# ADR 0002: PostgreSQL-backed sandbox exchange core

- **Status:** Accepted for sandbox development
- **Date:** 2027-01-01

## Context

The first release must validate ledger invariants, reservation accounting, matching behavior, and trade settlement without accepting real assets. The earlier Go order-book prototype is in-memory and cannot provide durable order state or atomic ledger settlement.

## Decision

- PostgreSQL is the durable source of truth for sandbox accounts, orders, holds, trades, and ledger postings.
- The API performs price-time matching inside a single database transaction.
- Each fill posts balanced base- and quote-currency entries atomically with trade and order updates.
- Buy orders reserve quote currency at the limit price; sell orders reserve base quantity.
- Idempotency keys protect sandbox credits and order submission.
- The sandbox release globally serializes order mutations with an advisory lock. This deliberately trades throughput for simpler correctness while the market/account lock model is validated.
- Only explicitly configured sandbox markets are accepted; the default is BTC-USD.
- A shared API key and caller-supplied actor ID are accepted only as local sandbox controls, not production identity.

## Consequences

- Orders and trades survive API restarts.
- Failed settlement rolls back the corresponding order/trade mutation.
- Cancellation releases the unfilled reservation while preserving the unfilled quantity in the order record.
- Multi-market throughput is intentionally limited until deterministic lock ordering and concurrency tests justify sharding the global lock.
- Production matching must undergo independent performance, concurrency, security, and regulatory review.
