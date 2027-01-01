"""Sandbox-only Wanger Exchange API.

Mutating routes require a configured sandbox API key and actor header.
Production trading, deposits, custody, and withdrawals are deliberately absent.
"""
import logging
import os
import re
import secrets
from hashlib import sha256
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app import exchange

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
TRADING_MODE = os.getenv("TRADING_MODE", "simulation").strip().lower()
LIVE_TRADING_ENABLED = os.getenv("LIVE_TRADING_ENABLED", "false").strip().lower() == "true"
SANDBOX_JURISDICTIONS = {
    code.strip().upper()
    for code in os.getenv("SANDBOX_JURISDICTIONS", "").split(",")
    if code.strip()
}
SANDBOX_MARKETS = {
    code.strip().upper()
    for code in os.getenv("SANDBOX_MARKETS", "BTC-USD").split(",")
    if code.strip()
}
logger = logging.getLogger("wanger_exchange.security")

if TRADING_MODE != "simulation" or LIVE_TRADING_ENABLED:
    raise RuntimeError(
        "Unsafe configuration: this release supports simulation mode only; "
        "live trading and customer asset operations are not implemented."
    )

app = FastAPI(
    title="Wanger Exchange API",
    version="0.2.0",
    description="Pre-launch sandbox API. It cannot process real assets or authorize production services.",
)


class RuntimeStatus(BaseModel):
    environment: str
    trading_mode: Literal["simulation"]
    live_trading_available: Literal[False]
    customer_deposits_available: Literal[False]
    custody_operations_available: Literal[False]
    withdrawals_available: Literal[False]


class JurisdictionStatus(BaseModel):
    country_code: str
    sandbox_feature_testing_enabled: bool
    production_services_enabled: Literal[False]
    note: str


class AccountRequest(BaseModel):
    currency: str = Field(pattern=r"^[A-Za-z]{3}$")

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class CreditRequest(BaseModel):
    currency: str = Field(pattern=r"^[A-Za-z]{3}$")
    amount_minor: int = Field(strict=True, gt=0, le=10**15)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class OrderRequest(BaseModel):
    market: str = Field(pattern=r"^[A-Za-z]{3}-[A-Za-z]{3}$")
    side: Literal["buy", "sell"]
    price_minor: int = Field(strict=True, gt=0, le=3_000_000_000)
    quantity: int = Field(strict=True, gt=0, le=3_000_000_000)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")

    @field_validator("market")
    @classmethod
    def normalize_market(cls, value: str) -> str:
        return value.upper()


def require_sandbox_actor(
    x_sandbox_key: str | None = Header(default=None),
    x_actor_id: str | None = Header(default=None),
) -> str:
    configured_key = os.getenv("SANDBOX_API_KEY", "").strip()
    if len(configured_key) < 32:
        raise HTTPException(status_code=503, detail="sandbox mutations require a SANDBOX_API_KEY of at least 32 characters")
    if not x_sandbox_key or not secrets.compare_digest(x_sandbox_key.encode(), configured_key.encode()):
        safe_actor = x_actor_id if x_actor_id and re.fullmatch(r"[A-Za-z0-9_.:@-]{3,80}", x_actor_id) else "anonymous"
        logger.warning("sandbox_auth_denied", extra={"actor_id": safe_actor})
        raise HTTPException(status_code=401, detail="invalid sandbox credentials")
    if not x_actor_id or not re.fullmatch(r"[A-Za-z0-9_.:@-]{3,80}", x_actor_id):
        raise HTTPException(status_code=401, detail="a valid X-Actor-ID header is required")
    try:
        limit = int(os.getenv("SANDBOX_RATE_LIMIT_PER_MINUTE", "120"))
    except ValueError:
        limit = 120
    exchange.enforce_rate_limit(sha256(configured_key.encode()).hexdigest(), x_actor_id, max(1, limit))
    return x_actor_id


@app.exception_handler(exchange.ExchangeError)
async def exchange_error_handler(_, exc: exchange.ExchangeError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "wanger-exchange-api"}


@app.get("/v1/system/status", response_model=RuntimeStatus)
def runtime_status() -> RuntimeStatus:
    return RuntimeStatus(
        environment=APP_ENV,
        trading_mode="simulation",
        live_trading_available=False,
        customer_deposits_available=False,
        custody_operations_available=False,
        withdrawals_available=False,
    )


@app.get("/v1/compliance/jurisdictions/{country_code}", response_model=JurisdictionStatus)
def jurisdiction_status(country_code: str) -> JurisdictionStatus:
    normalized = country_code.upper()
    if not re.fullmatch(r"[A-Z]{2}", normalized):
        raise HTTPException(status_code=422, detail="country_code must be ISO alpha-2 format")
    return JurisdictionStatus(
        country_code=normalized,
        sandbox_feature_testing_enabled=normalized in SANDBOX_JURISDICTIONS,
        production_services_enabled=False,
        note="Sandbox testing only. This flag is not legal authorization.",
    )


@app.post("/v1/sandbox/accounts", status_code=201)
def ensure_sandbox_account(payload: AccountRequest, actor: str = Depends(require_sandbox_actor)):
    return exchange.create_account(actor, payload.currency)


@app.post("/v1/sandbox/credits", status_code=201)
def add_sandbox_credit(payload: CreditRequest, actor: str = Depends(require_sandbox_actor)):
    return exchange.credit_sandbox_balance(actor, payload.currency, payload.amount_minor, payload.idempotency_key)


@app.get("/v1/sandbox/balances/{currency}")
def read_sandbox_balance(currency: str, actor: str = Depends(require_sandbox_actor)):
    if not re.fullmatch(r"[A-Za-z]{3}", currency):
        raise HTTPException(status_code=422, detail="currency must be a three-letter code")
    return exchange.account_balance(actor, currency.upper())


@app.post("/v1/sandbox/orders", status_code=201)
def submit_sandbox_order(payload: OrderRequest, actor: str = Depends(require_sandbox_actor)):
    if payload.market not in SANDBOX_MARKETS:
        raise HTTPException(status_code=422, detail="market is not enabled for sandbox testing")
    return exchange.place_limit_order(
        actor, payload.market, payload.side, payload.price_minor,
        payload.quantity, payload.idempotency_key,
    )


@app.get("/v1/sandbox/orders/{order_id}")
def read_sandbox_order(order_id: str, actor: str = Depends(require_sandbox_actor)):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", order_id):
        raise HTTPException(status_code=422, detail="order_id must be a UUID")
    return exchange.get_order(actor, order_id)


@app.delete("/v1/sandbox/orders/{order_id}")
def cancel_sandbox_order(order_id: str, actor: str = Depends(require_sandbox_actor)):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", order_id):
        raise HTTPException(status_code=422, detail="order_id must be a UUID")
    return exchange.cancel_order(actor, order_id)
