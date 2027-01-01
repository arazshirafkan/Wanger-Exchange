# Ledger Design

## Invariants

- Every posted transaction contains at least two entries.
- Entries use signed integer minor units; floating-point money is forbidden.
- Each currency balances independently to zero within a transaction.
- An idempotency key maps to exactly one transaction payload.
- Posted transactions and their entries are immutable.
- Matching-engine fills do not directly change ledger balances.
- Wallet/chain events are reconciled into ledger postings through separately authorized workflows.

## Current implementation

The Python domain module is an in-memory reference implementation for tests and sandbox simulation. The SQL migration expresses the intended PostgreSQL constraints and immutability guards. Neither is connected to real customer funds.

## Deliberately not implemented

- customer account provisioning;
- available-balance calculation and holds;
- settlement and withdrawal authorization;
- chain deposit/withdrawal processing;
- production database integration or reconciliation jobs.

These require separate designs, security review, and jurisdictional approval.
