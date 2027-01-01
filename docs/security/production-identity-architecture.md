# Production Identity and Access Architecture (Design Only)

**Status:** Proposed design. Not implemented or enabled.

## Objective

Replace the sandbox-only shared secret and caller-controlled actor header with Wanger ID-backed identity, service authentication, and server-enforced authorization before any production consideration.

## User authentication

- Use OpenID Connect Authorization Code Flow with PKCE for browser and native clients.
- Validate issuer, audience, signature, expiry, not-before, nonce, and allowed signing algorithms server-side.
- Resolve user identity only from validated token subject and issuer; never trust a caller-supplied owner or actor ID.
- Use short-lived access tokens. Refresh tokens, if issued, must rotate on every use, be bound to the client/session, and support family-wide revocation on replay.
- Require MFA for privileged actions and step-up authentication for sensitive account/security changes.
- Use secure, HttpOnly, SameSite cookies for browser sessions; protect state-changing cookie-authenticated requests against CSRF.
- Keep authentication and account recovery separate from exchange business logic.

## Authorization

- Define explicit roles and permissions, not role names embedded in client code.
- Apply deny-by-default RBAC plus resource/ownership checks (ABAC) in every API handler and service method.
- Separate customer, support, compliance, treasury, operator, and break-glass privileges.
- Require dual control for high-impact administrative actions; log approvals and execution as separate events.
- Never allow support or operator roles to silently impersonate a customer.

## Service-to-service identity

- Prefer workload identity or short-lived service credentials over static shared keys.
- Require mTLS or signed workload tokens with explicit issuer, audience, and narrow scopes between services.
- Rotate credentials automatically; store any unavoidable secrets in a managed secret store and never in source control.
- Keep service identities distinct from human identities.

## Session and token lifecycle

- Publish and consume signing keys through a controlled JWKS endpoint with overlapping rotation windows.
- Cache keys safely and fail closed for unknown key IDs or invalid signatures.
- Support immediate session/token revocation for compromised accounts and privileged sessions.
- Record session creation, refresh, revocation, MFA changes, permission changes, and denied privileged operations.

## Audit and abuse controls

- Emit structured security events with stable actor, subject, session, request, and correlation identifiers.
- Do not log passwords, access tokens, refresh tokens, recovery codes, private keys, or full payment credentials.
- Apply layered rate limits by account, session, IP/network signal, device risk, and endpoint class.
- Add anomaly detection and step-up controls for credential stuffing, session theft, unusual device changes, and account takeover.
- Protect audit delivery from application-level alteration; define retention and access policies.

## Rollout gates

1. Wanger ID publishes a reviewed OIDC discovery document, issuer, JWKS, supported flows, claim contract, and incident/revocation behavior.
2. Exchange validates tokens and maps immutable (issuer, subject) pairs to internal principals.
3. Authorization policy and ownership checks are tested across every endpoint.
4. MFA, recovery, session revocation, key rotation, and privileged access are independently tested.
5. Threat model, privacy review, penetration test, and incident-response exercises are approved.
6. Sandbox headers remain local-only and are disabled in every production profile.
7. No live-money capability is enabled by this design document.

## Current status

The exchange API still uses a local shared sandbox key and caller-supplied actor namespace. This document is a design contract only. Do not describe the exchange as using Wanger ID until the integration is implemented, tested, and independently reviewed.
