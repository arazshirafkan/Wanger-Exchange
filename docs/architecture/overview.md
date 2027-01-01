# Architecture Overview

## Implemented components

- **API service:** health, runtime safety status, and non-authoritative sandbox jurisdiction flags.
- **Matching engine prototype:** Go in-memory simulated limit orders and fills.
- **Sandbox exchange core:** PostgreSQL-backed API order matching, holds, trade records, and atomic ledger settlement. The Go prototype remains separate and is not yet the production matching service.

## Persistent sandbox exchange core

The API uses PostgreSQL transactions for account creation, synthetic test credits, limit-order acceptance, balance reservations, price-time matching, trade settlement, and cancellation. A global advisory lock serializes sandbox order mutations across markets until multi-market account-lock ordering is stress-tested. The default market allowlist contains only BTC-USD. Each fill posts balanced base- and quote-currency ledger entries in the same database transaction as order and trade state.

This is a correctness-oriented sandbox implementation, not a high-throughput production matching engine. It uses integer sandbox lots and integer currency minor units; fractional asset precision and market-specific tick/lot rules are not implemented.

## Planned components

Identity and access management, immutable double-entry ledger, wallet orchestration and chain adapters, compliance case management, risk controls, market surveillance, market data, customer portal, and operations console.

## Trust boundaries

1. Browser and mobile clients are untrusted.
2. API requests require authentication and authorization before account-specific features are added.
3. Matching must never directly mutate balances or custody state.
4. Ledger posting must be separate, idempotent, and audited.
5. Chain observations are external facts; internal ledger records remain the accounting source of truth.
6. Compliance and risk decisions fail closed.

## Target order lifecycle

received -> validated -> risk_checked -> accepted -> matched / partially_filled / open -> cancelled / expired

Every transition will be persisted and correlated by immutable identifiers. The current in-memory engine is a sandbox prototype, not a production order book.
