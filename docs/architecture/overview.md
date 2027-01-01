# Architecture Overview

## Implemented components

- **API service:** health, runtime safety status, and non-authoritative sandbox jurisdiction flags.
- **Matching engine:** in-memory simulated limit orders and fills. It does not settle funds, mutate balances, or call a blockchain.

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
