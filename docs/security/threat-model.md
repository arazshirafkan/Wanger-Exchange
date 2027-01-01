# Initial Threat Model

## Assets

Authentication credentials and sessions; custody keys and signing authority (not present in this repository); ledger integrity; customer identity and personal data (not present); privileged actions; build and deployment supply chain.

## Threats

- credential theft and account takeover;
- unauthorized privileged actions;
- order manipulation, replay, and duplicate submission;
- ledger imbalance or duplicate posting;
- compromised dependencies or CI workflows;
- secrets accidentally committed to this public repository;
- jurisdiction restrictions bypassed through client-side controls;
- denial of service and resource exhaustion.

## Baseline mitigations

- MFA and least-privilege maintainer access;
- server-side authorization and deny-by-default policy;
- idempotency keys and immutable audit events for future financial operations;
- dependency and secret scanning;
- request size limits, timeouts, rate limits, and structured logging;
- independent code review and security testing before production;
- no production secrets, customer data, or private operational procedures in this repository.

This is an initial engineering checklist, not a completed security assessment.
