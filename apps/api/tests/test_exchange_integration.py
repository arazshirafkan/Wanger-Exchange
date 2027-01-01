"""PostgreSQL-backed sandbox exchange integration tests."""
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="set TEST_DATABASE_URL to run PostgreSQL integration tests",
)

API_KEY = "ci-sandbox-test-key-0123456789abcdef"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("SANDBOX_API_KEY", API_KEY)
    with TestClient(app) as test_client:
        yield test_client


def headers(actor):
    return {"X-Sandbox-Key": API_KEY, "X-Actor-ID": actor}


def create_account(client, actor, currency):
    response = client.post("/v1/sandbox/accounts", json={"currency": currency}, headers=headers(actor))
    assert response.status_code == 201, response.text
    return response.json()


def credit(client, actor, currency, amount, key=None):
    response = client.post(
        "/v1/sandbox/credits",
        json={
            "currency": currency,
            "amount_minor": amount,
            "idempotency_key": key or f"credit-{uuid4()}",
        },
        headers=headers(actor),
    )
    assert response.status_code == 201, response.text
    return response.json()


def balance(client, actor, currency):
    response = client.get(f"/v1/sandbox/balances/{currency}", headers=headers(actor))
    assert response.status_code == 200, response.text
    return response.json()


def order(client, actor, side, price, quantity, key=None):
    response = client.post(
        "/v1/sandbox/orders",
        json={
            "market": "BTC-USD",
            "side": side,
            "price_minor": price,
            "quantity": quantity,
            "idempotency_key": key or f"order-{uuid4()}",
        },
        headers=headers(actor),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_mutations_require_sandbox_credentials(client):
    response = client.post("/v1/sandbox/accounts", json={"currency": "USD"})
    assert response.status_code == 401


def test_sandbox_credit_is_idempotent(client):
    actor = f"credit-user-{uuid4()}"
    create_account(client, actor, "USD")
    key = f"credit-{uuid4()}"
    first = credit(client, actor, "USD", 5000, key)
    replay = credit(client, actor, "USD", 5000, key)
    assert first["transaction_id"] == replay["transaction_id"]
    assert replay["replayed"] is True
    assert balance(client, actor, "USD")["posted_balance_minor"] == 5000


def test_persistent_matching_settlement_and_cancel_release(client):
    buyer = f"buyer-{uuid4()}"
    seller = f"seller-{uuid4()}"
    for actor in (buyer, seller):
        create_account(client, actor, "BTC")
        create_account(client, actor, "USD")
    credit(client, buyer, "USD", 50_000)
    credit(client, seller, "BTC", 100)

    sell = order(client, seller, "sell", 1_000, 10)
    buy = order(client, buyer, "buy", 1_200, 5)

    assert buy["status"] == "filled"
    assert buy["remaining_quantity"] == 0
    assert len(buy["fills"]) == 1
    assert buy["fills"][0]["price_minor"] == 1_000
    assert buy["fills"][0]["quantity"] == 5

    assert balance(client, buyer, "BTC")["posted_balance_minor"] == 5
    assert balance(client, buyer, "USD")["posted_balance_minor"] == 45_000
    assert balance(client, seller, "BTC")["posted_balance_minor"] == 95
    assert balance(client, seller, "USD")["posted_balance_minor"] == 5_000

    seller_base = balance(client, seller, "BTC")
    assert seller_base["held_minor"] == 5
    assert seller_base["available_minor"] == 90

    order_id = sell["order_id"]
    cancel = client.delete(f"/v1/sandbox/orders/{order_id}", headers=headers(seller))
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "cancelled"
    assert balance(client, seller, "BTC")["held_minor"] == 0
    assert balance(client, seller, "BTC")["available_minor"] == 95

    read = client.get(f"/v1/sandbox/orders/{order_id}", headers=headers(seller))
    assert read.status_code == 200
    assert read.json()["status"] == "cancelled"
    assert read.json()["remaining_quantity"] == 5


def test_insufficient_funds_reject_order(client):
    actor = f"poor-{uuid4()}"
    create_account(client, actor, "BTC")
    create_account(client, actor, "USD")
    response = client.post(
        "/v1/sandbox/orders",
        json={"market": "BTC-USD", "side": "buy", "price_minor": 100, "quantity": 1,
              "idempotency_key": f"poor-order-{uuid4()}"},
        headers=headers(actor),
    )
    assert response.status_code == 409

def test_order_idempotency_and_actor_scoped_access(client):
    owner = f"owner-{uuid4()}"
    intruder = f"intruder-{uuid4()}"
    create_account(client, owner, "BTC")
    create_account(client, owner, "USD")
    credit(client, owner, "USD", 20_000)
    key = f"same-order-{uuid4()}"
    first = order(client, owner, "buy", 100, 10, key)
    replay = order(client, owner, "buy", 100, 10, key)
    assert first["order_id"] == replay["order_id"]
    assert replay["replayed"] is True

    hidden = client.get(f"/v1/sandbox/orders/{first['order_id']}", headers=headers(intruder))
    assert hidden.status_code == 404
    forbidden_cancel = client.delete(
        f"/v1/sandbox/orders/{first['order_id']}", headers=headers(intruder)
    )
    assert forbidden_cancel.status_code == 404


def test_order_mutation_is_audited(client):
    actor = f"audit-{uuid4()}"
    create_account(client, actor, "BTC")
    create_account(client, actor, "USD")
    credit(client, actor, "USD", 10_000)
    submitted = order(client, actor, "buy", 50, 2)
    import psycopg
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn:
        count = conn.execute(
            """SELECT COUNT(*) FROM security_audit_events
               WHERE actor_id=%s AND action='exchange.order.place'
                 AND target_id=%s AND outcome='success'""",
            (actor, submitted["order_id"]),
        ).fetchone()[0]
    assert count == 1

def test_missing_sandbox_key_fails_closed(client, monkeypatch):
    monkeypatch.delenv("SANDBOX_API_KEY", raising=False)
    response = client.post("/v1/sandbox/accounts", json={"currency": "USD"},
                           headers={"X-Actor-ID": f"actor-{uuid4()}"})
    assert response.status_code == 503


def test_database_rate_limit_is_shared_key_scoped(client):
    from hashlib import sha256
    from app.exchange import ExchangeError, enforce_rate_limit

    fingerprint = sha256(f"rate-key-{uuid4()}".encode()).hexdigest()
    actor = f"rate-actor-{uuid4()}"
    enforce_rate_limit(fingerprint, actor, limit=2)
    enforce_rate_limit(fingerprint, actor, limit=2)
    with pytest.raises(ExchangeError) as exc:
        enforce_rate_limit(fingerprint, actor, limit=2)
    assert exc.value.status_code == 429

def test_market_must_be_explicitly_enabled(client):
    actor = f"market-{uuid4()}"
    create_account(client, actor, "ETH")
    create_account(client, actor, "USD")
    credit(client, actor, "USD", 1000)
    response = client.post(
        "/v1/sandbox/orders",
        json={"market": "ETH-USD", "side": "buy", "price_minor": 10, "quantity": 1,
              "idempotency_key": f"disabled-market-{uuid4()}"},
        headers=headers(actor),
    )
    assert response.status_code == 422

def test_fractional_minor_units_are_rejected(client):
    actor = f"strict-{uuid4()}"
    create_account(client, actor, "USD")
    response = client.post(
        "/v1/sandbox/credits",
        json={"currency": "USD", "amount_minor": 10.5, "idempotency_key": f"strict-{uuid4()}"},
        headers=headers(actor),
    )
    assert response.status_code == 422
