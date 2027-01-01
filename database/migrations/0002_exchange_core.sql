-- Persistent sandbox exchange core. No live asset or payment integration.
CREATE TABLE ledger_accounts (
    id UUID PRIMARY KEY,
    owner_id TEXT NOT NULL,
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    account_type TEXT NOT NULL CHECK (account_type IN ('customer_sandbox', 'system')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen', 'closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (owner_id, currency, account_type)
);

ALTER TABLE ledger_entries
    ADD CONSTRAINT ledger_entries_account_fk
    FOREIGN KEY (account_id) REFERENCES ledger_accounts(id);

CREATE VIEW ledger_account_balances AS
SELECT a.id AS account_id, a.owner_id, a.currency, a.account_type, a.status,
       COALESCE(SUM(e.amount_minor), 0)::BIGINT AS posted_balance_minor
FROM ledger_accounts a
LEFT JOIN ledger_entries e ON e.account_id = a.id
GROUP BY a.id, a.owner_id, a.currency, a.account_type, a.status;

CREATE TABLE exchange_orders (
    id UUID PRIMARY KEY,
    owner_id TEXT NOT NULL,
    market TEXT NOT NULL CHECK (market ~ '^[A-Z0-9]{2,12}-[A-Z0-9]{2,12}$'),
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    order_type TEXT NOT NULL DEFAULT 'limit' CHECK (order_type = 'limit'),
    price_minor BIGINT NOT NULL CHECK (price_minor > 0),
    quantity BIGINT NOT NULL CHECK (quantity > 0),
    remaining_quantity BIGINT NOT NULL CHECK (remaining_quantity >= 0 AND remaining_quantity <= quantity),
    status TEXT NOT NULL CHECK (status IN ('open', 'partially_filled', 'filled', 'cancelled')),
    idempotency_key TEXT NOT NULL UNIQUE,
    request_fingerprint CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX exchange_orders_book_idx
    ON exchange_orders(market, side, price_minor, created_at, id)
    WHERE status IN ('open', 'partially_filled');

CREATE TABLE exchange_trades (
    id UUID PRIMARY KEY,
    market TEXT NOT NULL,
    buy_order_id UUID NOT NULL REFERENCES exchange_orders(id),
    sell_order_id UUID NOT NULL REFERENCES exchange_orders(id),
    price_minor BIGINT NOT NULL CHECK (price_minor > 0),
    quantity BIGINT NOT NULL CHECK (quantity > 0),
    ledger_transaction_id UUID NOT NULL UNIQUE REFERENCES ledger_transactions(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX exchange_trades_market_time_idx ON exchange_trades(market, created_at DESC);

CREATE TABLE ledger_holds (
    id UUID PRIMARY KEY,
    order_id UUID NOT NULL REFERENCES exchange_orders(id),
    account_id UUID NOT NULL REFERENCES ledger_accounts(id),
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    original_amount_minor BIGINT NOT NULL CHECK (original_amount_minor > 0),
    remaining_amount_minor BIGINT NOT NULL CHECK (remaining_amount_minor >= 0),
    status TEXT NOT NULL CHECK (status IN ('active', 'released')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    released_at TIMESTAMPTZ,
    UNIQUE(order_id, account_id),
    CHECK ((status = 'active' AND remaining_amount_minor > 0 AND released_at IS NULL)
        OR (status = 'released' AND remaining_amount_minor = 0 AND released_at IS NOT NULL))
);
CREATE INDEX ledger_holds_account_active_idx
    ON ledger_holds(account_id) WHERE status = 'active';

CREATE TABLE security_audit_events (
    id UUID PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX security_audit_events_actor_time_idx
    ON security_audit_events(actor_id, created_at DESC);
CREATE INDEX security_audit_events_target_idx
    ON security_audit_events(target_type, target_id);

-- Audit records are append-only, including for application roles.
CREATE FUNCTION reject_security_audit_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'security audit events are append-only';
END;
$$;
CREATE TRIGGER security_audit_append_only
BEFORE UPDATE OR DELETE ON security_audit_events
FOR EACH ROW EXECUTE FUNCTION reject_security_audit_mutation();

-- One rolling fixed-minute counter per sandbox key fingerprint; raw secrets are never stored.
CREATE TABLE sandbox_rate_limits (
    key_fingerprint CHAR(64) PRIMARY KEY CHECK (key_fingerprint ~ '^[0-9a-f]{64}$'),
    window_start TIMESTAMPTZ NOT NULL,
    request_count INTEGER NOT NULL CHECK (request_count > 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Cross-table currency invariants: an entry/hold must use its account's currency.
CREATE FUNCTION ensure_ledger_entry_currency_matches_account()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE account_currency CHAR(3);
BEGIN
    SELECT currency INTO account_currency FROM ledger_accounts WHERE id = NEW.account_id;
    IF account_currency IS NULL OR account_currency <> NEW.currency THEN
        RAISE EXCEPTION 'ledger entry currency must match its account currency';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER ledger_entry_account_currency
BEFORE INSERT OR UPDATE ON ledger_entries
FOR EACH ROW EXECUTE FUNCTION ensure_ledger_entry_currency_matches_account();

CREATE FUNCTION ensure_hold_currency_matches_account()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE account_currency CHAR(3);
BEGIN
    SELECT currency INTO account_currency FROM ledger_accounts WHERE id = NEW.account_id;
    IF account_currency IS NULL OR account_currency <> NEW.currency THEN
        RAISE EXCEPTION 'ledger hold currency must match its account currency';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER ledger_hold_account_currency
BEFORE INSERT OR UPDATE ON ledger_holds
FOR EACH ROW EXECUTE FUNCTION ensure_hold_currency_matches_account();

CREATE FUNCTION validate_exchange_trade_orders()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    buy_market TEXT;
    sell_market TEXT;
    buy_side TEXT;
    sell_side TEXT;
    buy_limit BIGINT;
    sell_limit BIGINT;
    buy_remaining BIGINT;
    sell_remaining BIGINT;
BEGIN
    SELECT market, side, price_minor, remaining_quantity
      INTO buy_market, buy_side, buy_limit, buy_remaining
      FROM exchange_orders WHERE id = NEW.buy_order_id;
    SELECT market, side, price_minor, remaining_quantity
      INTO sell_market, sell_side, sell_limit, sell_remaining
      FROM exchange_orders WHERE id = NEW.sell_order_id;

    IF buy_market IS NULL OR sell_market IS NULL
       OR buy_side <> 'buy' OR sell_side <> 'sell'
       OR buy_market <> sell_market OR NEW.market <> buy_market THEN
        RAISE EXCEPTION 'trade must reference a buy and sell order in the same market';
    END IF;
    IF NEW.price_minor > buy_limit OR NEW.price_minor < sell_limit THEN
        RAISE EXCEPTION 'trade price is outside the two order limits';
    END IF;
    IF NEW.quantity > buy_remaining OR NEW.quantity > sell_remaining THEN
        RAISE EXCEPTION 'trade quantity exceeds an order remaining quantity';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER exchange_trade_order_invariants
BEFORE INSERT ON exchange_trades
FOR EACH ROW EXECUTE FUNCTION validate_exchange_trade_orders();
