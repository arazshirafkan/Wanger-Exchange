import pytest

from app.ledger import (
    IdempotencyConflictError,
    InMemoryLedger,
    LedgerEntry,
    LedgerValidationError,
    validate_entries,
)


def balanced_entries():
    return (
        LedgerEntry(account_id="customer-1", currency="USD", amount_minor=-1250, memo="debit"),
        LedgerEntry(account_id="clearing-1", currency="USD", amount_minor=1250, memo="credit"),
    )


def test_accepts_balanced_transaction():
    validate_entries(balanced_entries())


def test_rejects_unbalanced_transaction():
    with pytest.raises(LedgerValidationError):
        validate_entries((
            LedgerEntry("customer-1", "USD", -100),
            LedgerEntry("clearing-1", "USD", 99),
        ))


def test_rejects_single_entry():
    with pytest.raises(LedgerValidationError):
        validate_entries((LedgerEntry("customer-1", "USD", 100),))


def test_balances_each_currency_independently():
    with pytest.raises(LedgerValidationError):
        validate_entries((
            LedgerEntry("a", "USD", -100),
            LedgerEntry("b", "EUR", 100),
        ))


def test_idempotent_replay_returns_original_transaction():
    ledger = InMemoryLedger()
    first = ledger.post("tx-1", "request-1", balanced_entries())
    second = ledger.post("tx-2", "request-1", balanced_entries())
    assert second is first
    assert len(ledger.all()) == 1


def test_idempotency_key_cannot_be_reused_for_different_content():
    ledger = InMemoryLedger()
    ledger.post("tx-1", "request-1", balanced_entries())
    different = (
        LedgerEntry("customer-1", "USD", -2000),
        LedgerEntry("clearing-1", "USD", 2000),
    )
    with pytest.raises(IdempotencyConflictError):
        ledger.post("tx-2", "request-1", different)


def test_posted_transaction_is_immutable():
    ledger = InMemoryLedger()
    transaction = ledger.post("tx-1", "request-1", balanced_entries())
    with pytest.raises((AttributeError, TypeError)):
        transaction.entries = ()
