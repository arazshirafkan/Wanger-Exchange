"""PostgreSQL-backed sandbox exchange workflows.

All monetary amounts and quantities are integer minor units/lots. This module
never connects to a blockchain, payment rail, or production custody system.
"""
from __future__ import annotations

from hashlib import sha256
import json
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row


class ExchangeError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def connect_db():
    import os
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise ExchangeError("DATABASE_URL is not configured", 503)
    return psycopg.connect(url, row_factory=dict_row)


def _audit(cur, actor: str, action: str, target_type: str, target_id: str, outcome: str = "success", metadata: dict | None = None):
    cur.execute(
        """INSERT INTO security_audit_events
           (id, actor_id, action, target_type, target_id, outcome, metadata)
           VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)""",
        (uuid4(), actor, action, target_type, target_id, outcome,
         json.dumps(metadata or {}, separators=(",", ":"))),
    )


def _post_ledger_transaction(cur, transaction_id, idempotency_key, reference_type, reference_id, entries):
    cur.execute(
        """INSERT INTO ledger_transactions
           (id, idempotency_key, reference_type, reference_id, status)
           VALUES (%s, %s, %s, %s, 'pending')""",
        (transaction_id, idempotency_key, reference_type, str(reference_id)),
    )
    for account_id, currency, amount, memo in entries:
        cur.execute(
            """INSERT INTO ledger_entries
               (id, transaction_id, account_id, currency, amount_minor, memo)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (uuid4(), transaction_id, account_id, currency, amount, memo),
        )
    cur.execute(
        "UPDATE ledger_transactions SET status='posted', posted_at=now() WHERE id=%s",
        (transaction_id,),
    )


def create_account(actor: str, currency: str):
    currency = currency.upper()
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO ledger_accounts (id, owner_id, currency, account_type)
               VALUES (%s, %s, %s, 'customer_sandbox')
               ON CONFLICT (owner_id, currency, account_type) DO NOTHING
               RETURNING id, owner_id, currency, status""",
            (uuid4(), actor, currency),
        )
        account = cur.fetchone()
        if account is None:
            cur.execute(
                """SELECT id, owner_id, currency, status FROM ledger_accounts
                   WHERE owner_id=%s AND currency=%s AND account_type='customer_sandbox'""",
                (actor, currency),
            )
            account = cur.fetchone()
        _audit(cur, actor, "sandbox.account.ensure", "ledger_account", str(account["id"]), metadata={"currency": currency})
        return account


def credit_sandbox_balance(actor: str, currency: str, amount_minor: int, idempotency_key: str):
    currency = currency.upper()
    fingerprint = sha256(f"{actor}|{currency}|{amount_minor}".encode()).hexdigest()
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (idempotency_key,))
        cur.execute(
            "SELECT id, reference_id FROM ledger_transactions WHERE idempotency_key=%s",
            (idempotency_key,),
        )
        existing = cur.fetchone()
        if existing:
            if existing["reference_id"] != fingerprint:
                raise ExchangeError("idempotency key was already used with different credit details", 409)
            return {"transaction_id": str(existing["id"]), "replayed": True}

        cur.execute(
            """SELECT id, status FROM ledger_accounts
               WHERE owner_id=%s AND currency=%s AND account_type='customer_sandbox'
               FOR UPDATE""",
            (actor, currency),
        )
        customer = cur.fetchone()
        if not customer:
            raise ExchangeError("create the sandbox account before adding test credits", 404)
        if customer["status"] != "active":
            raise ExchangeError("account is not active", 409)

        system_owner = f"__sandbox_faucet__:{currency}"
        cur.execute(
            """INSERT INTO ledger_accounts (id, owner_id, currency, account_type)
               VALUES (%s, %s, %s, 'system')
               ON CONFLICT (owner_id, currency, account_type) DO NOTHING""",
            (uuid4(), system_owner, currency),
        )
        cur.execute(
            """SELECT id FROM ledger_accounts
               WHERE owner_id=%s AND currency=%s AND account_type='system' FOR UPDATE""",
            (system_owner, currency),
        )
        system = cur.fetchone()
        transaction_id = uuid4()
        _post_ledger_transaction(
            cur, transaction_id, idempotency_key, "sandbox_credit", fingerprint,
            [
                (system["id"], currency, -amount_minor, "sandbox faucet issuance"),
                (customer["id"], currency, amount_minor, "sandbox test credit"),
            ],
        )
        _audit(cur, actor, "sandbox.credit", "ledger_transaction", str(transaction_id),
               metadata={"currency": currency, "amount_minor": amount_minor})
        return {"transaction_id": str(transaction_id), "replayed": False}


def account_balance(actor: str, currency: str):
    currency = currency.upper()
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT b.account_id, b.currency, b.posted_balance_minor,
                      COALESCE(h.held_minor, 0)::BIGINT AS held_minor,
                      (b.posted_balance_minor - COALESCE(h.held_minor, 0))::BIGINT AS available_minor
               FROM ledger_account_balances b
               LEFT JOIN (
                   SELECT account_id, SUM(remaining_amount_minor) AS held_minor
                   FROM ledger_holds WHERE status='active' GROUP BY account_id
               ) h ON h.account_id=b.account_id
               WHERE b.owner_id=%s AND b.currency=%s AND b.account_type='customer_sandbox'""",
            (actor, currency),
        )
        row = cur.fetchone()
        if not row:
            raise ExchangeError("sandbox account not found", 404)
        _audit(cur, actor, "sandbox.balance.read", "ledger_account", str(row["account_id"]),
               metadata={"currency": currency})
        return {key: (str(value) if key == "account_id" else value) for key, value in row.items()}


def _account_for(cur, owner_id: str, currency: str):
    cur.execute(
        """SELECT id, status FROM ledger_accounts
           WHERE owner_id=%s AND currency=%s AND account_type='customer_sandbox' FOR UPDATE""",
        (owner_id, currency),
    )
    row = cur.fetchone()
    if not row or row["status"] != "active":
        raise ExchangeError(f"active {currency} sandbox account is required for both sides of a trade", 409)
    return row["id"]


def _available_minor(cur, account_id):
    cur.execute(
        """SELECT b.posted_balance_minor - COALESCE(SUM(h.remaining_amount_minor), 0) AS available
           FROM ledger_account_balances b
           LEFT JOIN ledger_holds h ON h.account_id=b.account_id AND h.status='active'
           WHERE b.account_id=%s
           GROUP BY b.account_id, b.posted_balance_minor""",
        (account_id,),
    )
    return int(cur.fetchone()["available"])


def place_limit_order(actor: str, market: str, side: str, price_minor: int, quantity: int, idempotency_key: str):
    base, quote = market.split("-")
    fingerprint = sha256(
        f"{actor}|{market}|{side}|{price_minor}|{quantity}".encode()
    ).hexdigest()
    order_id = uuid4()
    if price_minor * quantity > 9_000_000_000_000_000_000:
        raise ExchangeError("order notional exceeds the supported integer range", 422)
    with connect_db() as conn, conn.cursor() as cur:
        # Sandbox safety: serialize order mutations globally until multi-market
        # account-lock ordering has been stress-tested and formally reviewed.
        cur.execute("SELECT pg_advisory_xact_lock(741852963)")
        # Lock the idempotency key before the market to avoid duplicate-request races.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (idempotency_key,))
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (market,))
        cur.execute(
            """SELECT id, request_fingerprint, status, remaining_quantity
               FROM exchange_orders WHERE idempotency_key=%s""",
            (idempotency_key,),
        )
        existing = cur.fetchone()
        if existing:
            if existing["request_fingerprint"].strip() != fingerprint:
                raise ExchangeError("idempotency key was already used with a different order", 409)
            return {
                "order_id": str(existing["id"]), "status": existing["status"],
                "remaining_quantity": existing["remaining_quantity"], "replayed": True, "fills": [],
            }

        base_account = _account_for(cur, actor, base)
        quote_account = _account_for(cur, actor, quote)
        hold_account = quote_account if side == "buy" else base_account
        hold_currency = quote if side == "buy" else base
        reserve_amount = price_minor * quantity if side == "buy" else quantity
        available = _available_minor(cur, hold_account)
        if available < reserve_amount:
            raise ExchangeError("insufficient available sandbox balance", 409)

        cur.execute(
            """INSERT INTO exchange_orders
               (id, owner_id, market, side, order_type, price_minor, quantity,
                remaining_quantity, status, idempotency_key, request_fingerprint)
               VALUES (%s, %s, %s, %s, 'limit', %s, %s, %s, 'open', %s, %s)""",
            (order_id, actor, market, side, price_minor, quantity, quantity, idempotency_key, fingerprint),
        )
        cur.execute(
            """INSERT INTO ledger_holds
               (id, order_id, account_id, currency, original_amount_minor,
                remaining_amount_minor, status)
               VALUES (%s, %s, %s, %s, %s, %s, 'active')""",
            (uuid4(), order_id, hold_account, hold_currency, reserve_amount, reserve_amount),
        )

        remaining = quantity
        fills = []
        opposite = "sell" if side == "buy" else "buy"
        comparison = "<=" if side == "buy" else ">="
        ordering = "ASC" if side == "buy" else "DESC"
        cur.execute(
            f"""SELECT id, owner_id, side, price_minor, remaining_quantity
                FROM exchange_orders
                WHERE market=%s AND side=%s AND status IN ('open', 'partially_filled')
                  AND price_minor {comparison} %s AND owner_id <> %s
                ORDER BY price_minor {ordering}, created_at ASC, id ASC
                FOR UPDATE""",
            (market, opposite, price_minor, actor),
        )
        candidates = cur.fetchall()

        for resting in candidates:
            if remaining <= 0:
                break
            fill_qty = min(remaining, int(resting["remaining_quantity"]))
            trade_price = int(resting["price_minor"])
            buyer = {"id": order_id, "owner_id": actor, "side": side, "price_minor": price_minor} if side == "buy" else resting
            seller = resting if side == "buy" else {"id": order_id, "owner_id": actor, "side": side, "price_minor": price_minor}
            buyer_base = _account_for(cur, buyer["owner_id"], base)
            buyer_quote = _account_for(cur, buyer["owner_id"], quote)
            seller_base = _account_for(cur, seller["owner_id"], base)
            seller_quote = _account_for(cur, seller["owner_id"], quote)

            trade_id = uuid4()
            ledger_tx_id = uuid4()
            notional = trade_price * fill_qty
            trade_idempotency = f"trade:{trade_id}"
            _post_ledger_transaction(
                cur, ledger_tx_id, trade_idempotency, "exchange_trade", str(trade_id),
                [
                    (buyer_base, base, fill_qty, "sandbox trade base credit"),
                    (seller_base, base, -fill_qty, "sandbox trade base debit"),
                    (buyer_quote, quote, -notional, "sandbox trade quote debit"),
                    (seller_quote, quote, notional, "sandbox trade quote credit"),
                ],
            )
            cur.execute(
                """INSERT INTO exchange_trades
                   (id, market, buy_order_id, sell_order_id, price_minor, quantity, ledger_transaction_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (trade_id, market, buyer["id"], seller["id"], trade_price, fill_qty, ledger_tx_id),
            )

            # Release the limit-price reservation, not only execution notional.
            for matched_order in (buyer, seller):
                cur.execute("SELECT id, remaining_amount_minor FROM ledger_holds WHERE order_id=%s AND status='active' FOR UPDATE",
                            (matched_order["id"],))
                hold = cur.fetchone()
                release = int(matched_order["price_minor"]) * fill_qty if matched_order["side"] == "buy" else fill_qty
                new_held = int(hold["remaining_amount_minor"]) - release
                if new_held < 0:
                    raise ExchangeError("internal reservation invariant violated", 500)
                cur.execute(
                    """UPDATE ledger_holds
                       SET remaining_amount_minor=%s,
                           status=CASE WHEN %s=0 THEN 'released' ELSE 'active' END,
                           released_at=CASE WHEN %s=0 THEN now() ELSE NULL END
                       WHERE id=%s""",
                    (new_held, new_held, new_held, hold["id"]),
                )

            resting_remaining = int(resting["remaining_quantity"]) - fill_qty
            resting_status = "filled" if resting_remaining == 0 else "partially_filled"
            cur.execute(
                "UPDATE exchange_orders SET remaining_quantity=%s, status=%s, updated_at=now() WHERE id=%s",
                (resting_remaining, resting_status, resting["id"]),
            )
            remaining -= fill_qty
            fills.append({
                "trade_id": str(trade_id), "price_minor": trade_price,
                "quantity": fill_qty, "counter_order_id": str(resting["id"]),
            })

        status = "filled" if remaining == 0 else ("partially_filled" if fills else "open")
        cur.execute(
            "UPDATE exchange_orders SET remaining_quantity=%s, status=%s, updated_at=now() WHERE id=%s",
            (remaining, status, order_id),
        )
        _audit(cur, actor, "exchange.order.place", "exchange_order", str(order_id),
               metadata={"market": market, "side": side, "price_minor": price_minor, "quantity": quantity, "fills": len(fills)})
        return {
            "order_id": str(order_id), "status": status, "remaining_quantity": remaining,
            "replayed": False, "fills": fills,
        }


def cancel_order(actor: str, order_id: str):
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT market FROM exchange_orders WHERE id=%s", (order_id,))
        found = cur.fetchone()
        if not found:
            raise ExchangeError("order not found", 404)
        cur.execute("SELECT pg_advisory_xact_lock(741852963)")
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (found["market"],))
        cur.execute(
            """SELECT id, owner_id, status FROM exchange_orders
               WHERE id=%s FOR UPDATE""",
            (order_id,),
        )
        order = cur.fetchone()
        if order["owner_id"] != actor:
            _audit(cur, actor, "exchange.order.cancel", "exchange_order", str(order_id),
                   outcome="denied", metadata={"reason": "actor_scope"})
            conn.commit()
            raise ExchangeError("order does not belong to this sandbox actor", 404)
        if order["status"] in ("filled", "cancelled"):
            return {"order_id": str(order_id), "status": order["status"], "already_final": True}
        cur.execute(
            """UPDATE exchange_orders SET status='cancelled', updated_at=now()
               WHERE id=%s""",
            (order_id,),
        )
        cur.execute(
            """UPDATE ledger_holds SET remaining_amount_minor=0, status='released', released_at=now()
               WHERE order_id=%s AND status='active'""",
            (order_id,),
        )
        _audit(cur, actor, "exchange.order.cancel", "exchange_order", str(order_id))
        return {"order_id": str(order_id), "status": "cancelled", "already_final": False}


def get_order(actor: str, order_id: str):
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT id, market, side, price_minor, quantity, remaining_quantity, status, created_at
               FROM exchange_orders WHERE id=%s AND owner_id=%s""",
            (order_id, actor),
        )
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT id FROM exchange_orders WHERE id=%s", (order_id,))
            exists = cur.fetchone()
            if exists:
                _audit(cur, actor, "exchange.order.read", "exchange_order", str(order_id),
                       outcome="denied", metadata={"reason": "actor_scope"})
                conn.commit()
            raise ExchangeError("order not found", 404)
        _audit(cur, actor, "exchange.order.read", "exchange_order", str(order_id))
        row["id"] = str(row["id"])
        row["created_at"] = row["created_at"].isoformat()
        return row

def enforce_rate_limit(key_fingerprint: str, actor: str, limit: int = 120):
    """Enforce a shared-key fixed-window limit across API workers."""
    denied = False
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO sandbox_rate_limits (key_fingerprint, window_start, request_count)
               VALUES (%s, date_trunc('minute', now()), 1)
               ON CONFLICT (key_fingerprint) DO UPDATE
               SET window_start = EXCLUDED.window_start,
                   request_count = CASE
                       WHEN sandbox_rate_limits.window_start = EXCLUDED.window_start
                       THEN sandbox_rate_limits.request_count + 1
                       ELSE 1
                   END,
                   updated_at = now()
               RETURNING request_count""",
            (key_fingerprint,),
        )
        count = int(cur.fetchone()["request_count"])
        if count > limit:
            _audit(cur, actor, "security.rate_limit", "sandbox_api_key",
                   key_fingerprint[:12], outcome="denied", metadata={"limit_per_minute": limit})
            denied = True
    if denied:
        raise ExchangeError("sandbox API rate limit exceeded", 429)


