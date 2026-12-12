"""An append-only double-entry ledger.

Amounts are integer cents. On a line, a positive amount is a debit and a
negative amount is a credit. Every entry must sum to exactly zero.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Iterable

ACCOUNT_TYPES = ("asset", "liability", "equity", "income", "expense")
# Account types whose natural (normal) balance is a credit.
_CREDIT_NORMAL = ("liability", "equity", "income")


class LedgerError(ValueError):
    """Raised when an operation would break a ledger rule."""


@dataclass(frozen=True)
class Line:
    account: str
    amount: int  # +debit / -credit, in cents


@dataclass(frozen=True)
class Entry:
    id: str
    date: dt.date
    description: str
    lines: tuple
    reverses: str | None = None


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


class Ledger:
    def __init__(self) -> None:
        self._accounts: dict[str, str] = {}
        self._entries: list[Entry] = []
        self._by_id: dict[str, Entry] = {}
        self._reversed: set[str] = set()

    # ---- accounts -------------------------------------------------------
    def add_account(self, name: str, type: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise LedgerError("account name must be a non-empty string")
        if type not in ACCOUNT_TYPES:
            raise LedgerError(f"account type must be one of {ACCOUNT_TYPES}")
        if name in self._accounts:
            raise LedgerError(f"account already exists: {name}")
        self._accounts[name] = type

    @property
    def accounts(self) -> dict:
        return dict(self._accounts)

    # ---- posting --------------------------------------------------------
    def post(self, id: str, date: dt.date, description: str,
             lines: Iterable[tuple[str, int]]) -> Entry:
        """Record a balanced entry. Entries can never be edited or deleted."""
        return self._post(id, date, description, lines, reverses=None)

    def _post(self, id, date, description, lines, reverses) -> Entry:
        if not isinstance(id, str) or not id:
            raise LedgerError("entry id must be a non-empty string")
        if id in self._by_id:
            raise LedgerError(f"duplicate entry id: {id}")
        if type(date) is not dt.date:
            raise LedgerError("date must be a datetime.date")
        built = []
        for item in lines:
            account, amount = item
            if account not in self._accounts:
                raise LedgerError(f"unknown account: {account!r}")
            if not _is_int(amount):
                raise LedgerError("amounts must be int cents (no floats, no bools)")
            if amount == 0:
                raise LedgerError("zero-amount lines are not allowed")
            built.append(Line(account, amount))
        if len(built) < 2:
            raise LedgerError("an entry needs at least two lines")
        total = sum(l.amount for l in built)
        if total != 0:
            raise LedgerError(f"entry does not balance: off by {total} cents")
        if reverses is not None:
            orig = self._by_id.get(reverses)
            if orig is None:
                raise LedgerError(f"cannot reverse unknown entry: {reverses}")
            if orig.reverses is not None:
                raise LedgerError("a reversal cannot itself be reversed")
            if reverses in self._reversed:
                raise LedgerError(f"entry already reversed: {reverses}")
            if tuple(Line(l.account, -l.amount) for l in orig.lines) != tuple(built):
                raise LedgerError("reversal lines must mirror the original")
            if date < orig.date:
                raise LedgerError("a reversal cannot be dated before the original")
        entry = Entry(id, date, str(description), tuple(built), reverses)
        self._entries.append(entry)
        self._by_id[id] = entry
        if reverses is not None:
            self._reversed.add(reverses)
        return entry

    def reverse(self, original_id: str, id: str, date: dt.date,
                description: str | None = None) -> Entry:
        """Undo an entry by posting its mirror image. The original stays in history."""
        orig = self._by_id.get(original_id)
        if orig is None:
            raise LedgerError(f"cannot reverse unknown entry: {original_id}")
        mirrored = [(l.account, -l.amount) for l in orig.lines]
        desc = description if description is not None else f"Reversal of {original_id}"
        return self._post(id, date, desc, mirrored, reverses=original_id)

    # ---- reading --------------------------------------------------------
    @property
    def entries(self) -> tuple:
        return tuple(self._entries)

    def entry(self, id: str) -> Entry:
        try:
            return self._by_id[id]
        except KeyError:
            raise LedgerError(f"unknown entry: {id}") from None

    def balance(self, account: str, as_of: dt.date | None = None) -> int:
        """Debit-positive balance in cents (credits show as negative)."""
        if account not in self._accounts:
            raise LedgerError(f"unknown account: {account!r}")
        total = 0
        for e in self._entries:
            if as_of is not None and e.date > as_of:
                continue
            for l in e.lines:
                if l.account == account:
                    total += l.amount
        return total

    def natural_balance(self, account: str, as_of: dt.date | None = None) -> int:
        """Balance shown the way accountants read it: liabilities, equity and
        income are positive when they hold a credit."""
        b = self.balance(account, as_of)
        return -b if self._accounts[account] in _CREDIT_NORMAL else b

    def trial_balance(self, as_of: dt.date | None = None) -> dict:
        tb = {name: self.balance(name, as_of) for name in self._accounts}
        if sum(tb.values()) != 0:  # impossible unless an invariant was broken
            raise LedgerError("trial balance does not sum to zero")
        return tb

    # ---- save / load ----------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "accounts": dict(self._accounts),
            "entries": [
                {"id": e.id, "date": e.date.isoformat(), "description": e.description,
                 "lines": [[l.account, l.amount] for l in e.lines], "reverses": e.reverses}
                for e in self._entries
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Ledger":
        """Rebuild a ledger by replaying every entry through the same checks."""
        led = cls()
        for name, typ in data["accounts"].items():
            led.add_account(name, typ)
        for e in data["entries"]:
            led._post(e["id"], dt.date.fromisoformat(e["date"]), e["description"],
                      [tuple(x) for x in e["lines"]], reverses=e.get("reverses"))
        return led
