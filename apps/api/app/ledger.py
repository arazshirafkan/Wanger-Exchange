"""Pure domain model for an append-only, double-entry ledger.

This module is not connected to customer balances or a production database.
Amounts are signed integer minor units; every currency must balance to zero.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from threading import RLock


class LedgerValidationError(ValueError):
    """Raised when a proposed ledger transaction is invalid."""


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused for different content."""


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    account_id: str
    currency: str
    amount_minor: int
    memo: str = ""


@dataclass(frozen=True, slots=True)
class LedgerTransaction:
    transaction_id: str
    idempotency_key: str
    entries: tuple[LedgerEntry, ...]
    created_at: datetime


def validate_entries(entries: tuple[LedgerEntry, ...]) -> None:
    if len(entries) < 2:
        raise LedgerValidationError("a double-entry transaction requires at least two entries")

    totals: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)
    for entry in entries:
        if not entry.account_id.strip():
            raise LedgerValidationError("account_id is required")
        if not re.fullmatch(r"[A-Z]{3}", entry.currency):
            raise LedgerValidationError("currency must be a three-letter uppercase code")
        if isinstance(entry.amount_minor, bool) or not isinstance(entry.amount_minor, int):
            raise LedgerValidationError("amount_minor must be an integer")
        if entry.amount_minor == 0:
            raise LedgerValidationError("zero-value entries are not allowed")
        totals[entry.currency] += entry.amount_minor
        counts[entry.currency] += 1

    for currency, total in totals.items():
        if counts[currency] < 2 or total != 0:
            raise LedgerValidationError(f"{currency} entries must contain at least two postings and balance to zero")


def _fingerprint(entries: tuple[LedgerEntry, ...]) -> str:
    payload = [
        {
            "account_id": item.account_id,
            "currency": item.currency,
            "amount_minor": item.amount_minor,
            "memo": item.memo,
        }
        for item in entries
    ]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


class InMemoryLedger:
    """Thread-safe append-only reference implementation for tests and simulation."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._transactions: dict[str, LedgerTransaction] = {}
        self._idempotency: dict[str, str] = {}
        self._fingerprints: dict[str, str] = {}

    def post(
        self,
        transaction_id: str,
        idempotency_key: str,
        entries: tuple[LedgerEntry, ...],
    ) -> LedgerTransaction:
        if not transaction_id.strip() or not idempotency_key.strip():
            raise LedgerValidationError("transaction_id and idempotency_key are required")
        validate_entries(entries)
        fingerprint = _fingerprint(entries)

        with self._lock:
            existing_id = self._idempotency.get(idempotency_key)
            if existing_id:
                if self._fingerprints[idempotency_key] != fingerprint:
                    raise IdempotencyConflictError("idempotency key was already used with different entries")
                return self._transactions[existing_id]
            if transaction_id in self._transactions:
                raise LedgerValidationError("transaction_id already exists")

            transaction = LedgerTransaction(
                transaction_id=transaction_id,
                idempotency_key=idempotency_key,
                entries=tuple(entries),
                created_at=datetime.now(timezone.utc),
            )
            self._transactions[transaction_id] = transaction
            self._idempotency[idempotency_key] = transaction_id
            self._fingerprints[idempotency_key] = fingerprint
            return transaction

    def get(self, transaction_id: str) -> LedgerTransaction | None:
        with self._lock:
            return self._transactions.get(transaction_id)

    def all(self) -> tuple[LedgerTransaction, ...]:
        with self._lock:
            return tuple(self._transactions.values())
