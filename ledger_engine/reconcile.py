"""Match bank statement lines to ledger lines on one account.

Bank amounts use the bank's view of your account: positive = money in (a debit
to your bank asset account), negative = money out.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .ledger import Ledger, LedgerError


@dataclass(frozen=True)
class BankLine:
    date: dt.date
    amount: int  # cents; + in, - out
    description: str = ""


@dataclass(frozen=True)
class Reconciliation:
    matched: tuple            # ((BankLine, entry_id), ...)
    unmatched_bank: tuple     # bank lines with no ledger entry
    unmatched_ledger: tuple   # ((entry_id, date, amount), ...) with no bank line

    @property
    def is_clean(self) -> bool:
        return not self.unmatched_bank and not self.unmatched_ledger


def reconcile(ledger: Ledger, account: str, bank_lines, tolerance_days: int = 3,
              as_of: dt.date | None = None) -> Reconciliation:
    """One-to-one matching on equal amount and date within `tolerance_days`.

    Greedy and deterministic: bank lines are taken oldest first, and each one
    takes the closest-dated unused ledger line. It does not search for a globally
    optimal pairing, so odd cases (many equal amounts, wide tolerance) can differ
    from what a person would pick.
    """
    if account not in ledger.accounts:
        raise LedgerError(f"unknown account: {account!r}")
    if tolerance_days < 0:
        raise ValueError("tolerance_days must be >= 0")

    pool = []  # (order, entry_id, date, amount)
    order = 0
    for e in ledger.entries:
        if as_of is not None and e.date > as_of:
            continue
        for l in e.lines:
            if l.account == account:
                pool.append((order, e.id, e.date, l.amount))
                order += 1

    used: set[int] = set()
    matched, unmatched_bank = [], []
    ordered_bank = sorted(enumerate(bank_lines), key=lambda p: (p[1].date, p[0]))
    for _, b in ordered_bank:
        best = None
        for item in pool:
            idx, _eid, d, amt = item
            if idx in used or amt != b.amount:
                continue
            gap = abs((d - b.date).days)
            if gap > tolerance_days:
                continue
            if best is None or (gap, idx) < (best[0], best[1][0]):
                best = (gap, item)
        if best is None:
            unmatched_bank.append(b)
        else:
            used.add(best[1][0])
            matched.append((b, best[1][1]))
    unmatched_ledger = tuple((eid, d, amt) for idx, eid, d, amt in pool if idx not in used)
    return Reconciliation(tuple(matched), tuple(unmatched_bank), unmatched_ledger)
