# Sandbox API

All mutating routes are simulation-only and require both headers:

- `X-Sandbox-Key`: matches the local `SANDBOX_API_KEY` secret.
- `X-Actor-ID`: sandbox account namespace, 3–80 safe characters.

A shared sandbox key is not production authentication and does not establish a verified customer identity. Do not expose this service to the public internet or reuse the key outside local testing.

## Start locally

1. Copy `.env.example` to `.env` and replace `SANDBOX_API_KEY` with a long random local secret.
2. Run `docker compose up --build -d`.
3. Apply migrations:
   ```sh
   docker compose exec -T postgres psql -U wanger -d wanger_exchange < database/migrations/0001_ledger.sql
   docker compose exec -T postgres psql -U wanger -d wanger_exchange < database/migrations/0002_exchange_core.sql
   ```
4. API docs: `http://127.0.0.1:8000/docs`.

The local database password in the Compose file is for disposable development only. Do not deploy this Compose configuration as production infrastructure.

## Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Liveness only |
| GET | `/v1/system/status` | Confirms all real-money capabilities are disabled |
| GET | `/v1/compliance/jurisdictions/{CC}` | Sandbox feature flag only; never legal authorization |
| POST | `/v1/sandbox/accounts` | Ensure an actor's currency account |
| POST | `/v1/sandbox/credits` | Issue test-only credits from a synthetic faucet |
| GET | `/v1/sandbox/balances/{CCY}` | Posted, held, and available sandbox balances |
| POST | `/v1/sandbox/orders` | Submit a limit order and match in the database transaction |
| GET | `/v1/sandbox/orders/{UUID}` | Read an actor's own order |
| DELETE | `/v1/sandbox/orders/{UUID}` | Cancel an open order and release its remaining hold |

Example headers:

```http
X-Sandbox-Key: local-only-secret
X-Actor-ID: demo-buyer
```

## Amount model

- Currency amounts are signed integer minor units.
- Order quantities are integer sandbox lots; fractional asset quantities are not implemented.
- `price_minor × quantity` must fit in a signed 64-bit integer.
- A buy reserves quote currency at its limit price; a sell reserves base quantity.
- Cancellation preserves the unfilled quantity in the order record while releasing the full remaining hold.
- A trade settles base and quote ledger entries atomically.
- Price improvement is released from the buyer's hold.
- Each currency balances independently in every posted ledger transaction.

## Important limitations

There is no customer authentication, KYC/AML decisioning, fiat rail, blockchain adapter, custody key, withdrawal flow, production market data, or production risk engine. The synthetic credit endpoint creates no real asset and must never be enabled in a live environment. All jurisdiction production flags are hard-coded false.
