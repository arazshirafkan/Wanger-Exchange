-- Initial append-only double-entry ledger schema.
-- Amounts are signed integer minor units. Each posted transaction must balance
-- independently for every currency. Apply only to a disposable development DB
-- until reviewed as part of the production migration process.

CREATE TABLE ledger_transactions (
    id UUID PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    reference_type TEXT NOT NULL,
    reference_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'posted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    posted_at TIMESTAMPTZ,
    CHECK ((status = 'pending' AND posted_at IS NULL) OR
           (status = 'posted' AND posted_at IS NOT NULL))
);

CREATE TABLE ledger_entries (
    id UUID PRIMARY KEY,
    transaction_id UUID NOT NULL REFERENCES ledger_transactions(id),
    account_id UUID NOT NULL,
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    amount_minor BIGINT NOT NULL CHECK (amount_minor <> 0),
    memo TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ledger_entries_transaction_id_idx
    ON ledger_entries(transaction_id);
CREATE INDEX ledger_entries_account_currency_idx
    ON ledger_entries(account_id, currency, created_at);

CREATE FUNCTION guard_ledger_transaction_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'posted' THEN
        RAISE EXCEPTION 'posted ledger transactions are immutable';
    END IF;
    IF TG_OP = 'DELETE' AND OLD.status = 'pending' THEN
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.status NOT IN ('pending', 'posted') THEN
        RAISE EXCEPTION 'invalid ledger transaction state';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ledger_transaction_immutable
BEFORE UPDATE OR DELETE ON ledger_transactions
FOR EACH ROW EXECUTE FUNCTION guard_ledger_transaction_mutation();

CREATE FUNCTION guard_ledger_entry_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF EXISTS (
            SELECT 1 FROM ledger_transactions
            WHERE id = OLD.transaction_id AND status = 'posted'
        ) OR EXISTS (
            SELECT 1 FROM ledger_transactions
            WHERE id = NEW.transaction_id AND status = 'posted'
        ) THEN
            RAISE EXCEPTION 'entries for posted ledger transactions are immutable';
        END IF;
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        IF EXISTS (
            SELECT 1 FROM ledger_transactions
            WHERE id = OLD.transaction_id AND status = 'posted'
        ) THEN
            RAISE EXCEPTION 'entries for posted ledger transactions are immutable';
        END IF;
        RETURN OLD;
    ELSE
        IF EXISTS (
            SELECT 1 FROM ledger_transactions
            WHERE id = NEW.transaction_id AND status = 'posted'
        ) THEN
            RAISE EXCEPTION 'entries for posted ledger transactions are immutable';
        END IF;
        RETURN NEW;
    END IF;
END;
$$;

CREATE TRIGGER ledger_entry_immutable
BEFORE INSERT OR UPDATE OR DELETE ON ledger_entries
FOR EACH ROW EXECUTE FUNCTION guard_ledger_entry_mutation();

CREATE FUNCTION assert_posted_ledger_transaction_balanced()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    entry_count BIGINT;
    unbalanced_currency CHAR(3);
BEGIN
    IF NEW.status <> 'posted' THEN
        RETURN NEW;
    END IF;

    SELECT COUNT(*) INTO entry_count
    FROM ledger_entries WHERE transaction_id = NEW.id;

    IF entry_count < 2 THEN
        RAISE EXCEPTION 'posted ledger transaction requires at least two entries';
    END IF;

    SELECT currency INTO unbalanced_currency
    FROM ledger_entries
    WHERE transaction_id = NEW.id
    GROUP BY currency
    HAVING SUM(amount_minor) <> 0
    LIMIT 1;

    IF unbalanced_currency IS NOT NULL THEN
        RAISE EXCEPTION 'ledger transaction is unbalanced for currency %', unbalanced_currency;
    END IF;

    RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER ledger_transaction_must_balance
AFTER INSERT OR UPDATE ON ledger_transactions
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
WHEN (NEW.status = 'posted')
EXECUTE FUNCTION assert_posted_ledger_transaction_balanced();
