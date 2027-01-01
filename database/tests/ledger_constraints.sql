-- PostgreSQL integration checks for the ledger migration.
\set ON_ERROR_STOP on

BEGIN;
INSERT INTO ledger_accounts (id, owner_id, currency, account_type) VALUES
 ('30000000-0000-4000-8000-000000000001', 'ci-customer', 'USD', 'customer_sandbox'),
 ('30000000-0000-4000-8000-000000000002', 'ci-clearing', 'USD', 'system'),
 ('30000000-0000-4000-8000-000000000003', 'ci-customer-2', 'USD', 'customer_sandbox'),
 ('30000000-0000-4000-8000-000000000004', 'ci-clearing-2', 'USD', 'system');
INSERT INTO ledger_transactions (id, idempotency_key, reference_type, reference_id)
VALUES ('10000000-0000-4000-8000-000000000001', 'ci-balanced-1', 'test', 'balanced');
INSERT INTO ledger_entries (id, transaction_id, account_id, currency, amount_minor)
VALUES
 ('20000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', 'USD', -500),
 ('20000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000002', 'USD', 500);
UPDATE ledger_transactions
SET status = 'posted', posted_at = now()
WHERE id = '10000000-0000-4000-8000-000000000001';
COMMIT;

-- Posted entries cannot be inserted into, edited, deleted, or moved out.
DO $$
BEGIN
    BEGIN
        UPDATE ledger_entries
        SET transaction_id = '10000000-0000-4000-8000-000000000099'
        WHERE id = '20000000-0000-4000-8000-000000000001';
        RAISE EXCEPTION 'expected posted-entry immutability guard to reject update';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'expected posted-entry immutability guard to reject update' THEN
            RAISE;
        END IF;
    END;
END;
$$;

-- Deferred balance validation must reject an unbalanced posting.
DO $$
BEGIN
    BEGIN
        INSERT INTO ledger_transactions (id, idempotency_key, reference_type, reference_id)
        VALUES ('10000000-0000-4000-8000-000000000002', 'ci-unbalanced-1', 'test', 'unbalanced');
        INSERT INTO ledger_entries (id, transaction_id, account_id, currency, amount_minor)
        VALUES
         ('20000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000002', '30000000-0000-4000-8000-000000000003', 'USD', -500),
         ('20000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000002', '30000000-0000-4000-8000-000000000004', 'USD', 400);
        UPDATE ledger_transactions
        SET status = 'posted', posted_at = now()
        WHERE id = '10000000-0000-4000-8000-000000000002';
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'expected deferred ledger balance constraint to reject posting';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'expected deferred ledger balance constraint to reject posting' THEN
            RAISE;
        END IF;
    END;
END;
$$;

-- Account and entry currencies must agree.
DO $$
BEGIN
    INSERT INTO ledger_transactions (id, idempotency_key, reference_type, reference_id)
    VALUES ('10000000-0000-4000-8000-000000000003', 'ci-currency-guard', 'test', 'currency-guard');
    BEGIN
        INSERT INTO ledger_entries (id, transaction_id, account_id, currency, amount_minor)
        VALUES ('20000000-0000-4000-8000-000000000005',
                '10000000-0000-4000-8000-000000000003',
                '30000000-0000-4000-8000-000000000001', 'EUR', 1);
        RAISE EXCEPTION 'expected account currency trigger to reject mismatched entry';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'expected account currency trigger to reject mismatched entry' THEN
            RAISE;
        END IF;
    END;
END;
$$;

-- A trade cannot pair orders from different markets.
DO $$
BEGIN
    INSERT INTO exchange_orders
      (id, owner_id, market, side, price_minor, quantity, remaining_quantity,
       status, idempotency_key, request_fingerprint)
    VALUES
      ('40000000-0000-4000-8000-000000000001', 'ci-buyer', 'BTC-USD', 'buy', 200, 2, 2,
       'open', 'ci-trade-buy', repeat('a', 64)),
      ('40000000-0000-4000-8000-000000000002', 'ci-seller', 'ETH-USD', 'sell', 100, 2, 2,
       'open', 'ci-trade-sell', repeat('b', 64));
    BEGIN
        INSERT INTO exchange_trades
          (id, market, buy_order_id, sell_order_id, price_minor, quantity, ledger_transaction_id)
        VALUES
          ('50000000-0000-4000-8000-000000000001', 'BTC-USD',
           '40000000-0000-4000-8000-000000000001',
           '40000000-0000-4000-8000-000000000002', 150, 1,
           '10000000-0000-4000-8000-000000000001');
        RAISE EXCEPTION 'expected trade order invariant trigger to reject mismatched market';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'expected trade order invariant trigger to reject mismatched market' THEN
            RAISE;
        END IF;
    END;
END;
$$;

-- Audit rows cannot be edited or deleted.
DO $$
BEGIN
    INSERT INTO security_audit_events
      (id, actor_id, action, target_type, target_id, outcome)
    VALUES
      ('60000000-0000-4000-8000-000000000001', 'ci-actor', 'test.audit', 'test', 'immutable', 'success');
    BEGIN
        UPDATE security_audit_events
        SET outcome='failure'
        WHERE id='60000000-0000-4000-8000-000000000001';
        RAISE EXCEPTION 'expected audit immutability trigger to reject update';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'expected audit immutability trigger to reject update' THEN
            RAISE;
        END IF;
    END;
END;
$$;
