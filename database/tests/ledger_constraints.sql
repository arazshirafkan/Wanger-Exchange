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
