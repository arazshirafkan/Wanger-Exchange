"""Sandbox-only API entry point."""
import os
import re
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
TRADING_MODE = os.getenv("TRADING_MODE", "simulation").strip().lower()
LIVE_TRADING_ENABLED = os.getenv("LIVE_TRADING_ENABLED", "false").strip().lower() == "true"
SANDBOX_JURISDICTIONS = {
    code.strip().upper()
    for code in os.getenv("SANDBOX_JURISDICTIONS", "").split(",")
    if code.strip()
}

if TRADING_MODE != "simulation" or LIVE_TRADING_ENABLED:
    raise RuntimeError(
        "Unsafe configuration: this release supports simulation mode only; "
        "live trading and customer asset operations are not implemented."
    )

app = FastAPI(
    title="Wanger Exchange API",
    version="0.1.0",
    description="Pre-launch sandbox API; health is not production-readiness or authorization.",
)


class RuntimeStatus(BaseModel):
    environment: str
    trading_mode: Literal["simulation"]
    live_trading_available: Literal[False]
    customer_deposits_available: Literal[False]
    custody_operations_available: Literal[False]


class JurisdictionStatus(BaseModel):
    country_code: str
    sandbox_feature_testing_enabled: bool
    production_services_enabled: Literal[False]
    note: str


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
