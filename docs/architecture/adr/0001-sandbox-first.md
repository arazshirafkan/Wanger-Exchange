# ADR 0001: Sandbox-first development

- **Status:** Accepted
- **Date:** 2027-01-01

## Context

Engineering is starting before jurisdiction-specific approvals are confirmed. The repository is public and the first implementation must be safe to inspect and run locally.

## Decision

All current services operate in simulation mode. Live trading, customer deposits, and custody operations are explicitly unavailable. Jurisdiction configuration can only enable sandbox feature testing and never production.

## Consequences

- Product and engineering work can proceed without representing the platform as a live exchange.
- Production launch requires a separate legal, compliance, security, and operational release process.
- Future services must preserve the same deny-by-default boundary.
