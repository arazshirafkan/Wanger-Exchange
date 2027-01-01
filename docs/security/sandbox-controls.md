# Sandbox Security Controls

## Implemented controls

- Every state-changing route requires a configured local sandbox key and actor header.
- The key is compared with a constant-time comparison; the secret is never logged.
- If the key is absent, mutations fail closed with HTTP 503.
- Incorrect credentials are rejected and logged without recording the supplied key.
- Authenticated sandbox requests share a PostgreSQL-backed fixed-window limit per API-key fingerprint; raw keys are never stored.
- Owner-scoped reads and cancellation prevent one actor from reading or cancelling another actor's orders.
- SQL transactions atomically combine order state, holds, trade records, and ledger postings.
- Per-market advisory locks serialize matching; idempotency keys are serialized to prevent duplicate submissions.
- Posted ledger entries and security audit events are append-only through database triggers.
- Order inputs use integer bounds and strict market/currency validation.
- Health and status endpoints do not expose credentials or account data.

## Not production controls

The sandbox key is a shared development secret, and `X-Actor-ID` is a caller-supplied sandbox namespace. This is not end-user authentication, authorization, MFA, or identity proofing. The current service has no production session system, per-user/device abuse controls, WAF policy, HSM integration, key ceremony, secret manager integration, or independent penetration test.

## Before any production consideration

Require a separate security design and review for identity/session management, MFA, RBAC/ABAC, device and withdrawal risk, rate limiting, abuse detection, secret rotation, privileged access, signed deployment artifacts, SBOM and dependency policy, centralized tamper-resistant logs, incident response, backup/restore exercises, penetration testing, and independent custody controls.

Never store production credentials, customer data, private keys, seed phrases, or sensitive operational procedures in this public repository.
