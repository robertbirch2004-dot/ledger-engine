# ledger-engine

![tests](https://github.com/robertbirch2004-dot/ledger-engine/actions/workflows/tests.yml/badge.svg)

A small double-entry accounting core in pure Python (standard library only).
It exists to make a handful of rules impossible to break:

- **Money is whole cents.** Floats are rejected, so `0.1 + 0.2` can never drift a penny.
- **Every entry balances to exactly zero**, or it is refused and leaves no trace.
- **History is append-only.** Entries are immutable. A mistake is fixed by posting a
  reversal, and the original stays on the books. A reversal can't be reversed or posted twice.
- **The books always balance.** The trial balance sums to zero after every operation,
  including 300 random entries and reversals in the test suite.
- **Loading replays every entry through the same checks**, so a tampered file is rejected.
- **Reconciliation** matches bank statement lines to ledger lines one-to-one.

## Example

`examples/month_end.py` posts a month of entries, then reconciles them against a bank statement:

```
matched: 4
  2026-01-01    5000.00  DEPOSIT        -> entry 1
  2026-01-07    1200.00  ACH CLIENT A   -> entry 2
  2026-01-09     -49.99  SAASCO         -> entry 3
  2026-01-15    -900.00  RENT           -> entry 4
on the bank statement but not in the books:
  2026-01-28     -12.50  BANK FEE
in the books but not on the bank statement:
  2026-01-20     800.00  entry 5

trial balance (debit +, credit -):
  Bank        6050.01
  Revenue    -2000.00
  Software      49.99
  Rent         900.00
  Owner      -5000.00
  TOTAL          0.00
```

It finds the bank fee nobody recorded and the invoice that was booked but never paid.

## Usage

```python
import datetime as dt
from ledger_engine import Ledger, parse_amount

led = Ledger()
led.add_account("Bank", "asset")
led.add_account("Revenue", "income")

# positive = debit, negative = credit, in cents
led.post("inv-1", dt.date(2026, 1, 6), "Client A pays",
         [("Bank", parse_amount("1200.00")), ("Revenue", -parse_amount("1200.00"))])

led.reverse("inv-1", "inv-1-rev", dt.date(2026, 1, 7))   # undo it, history kept
led.trial_balance()                                      # {'Bank': 0, 'Revenue': 0}
```

## Tests

```
python -m unittest discover -s tests -v
```

30 tests, mostly about what must never happen: unbalanced entries, floats, double reversals,
tampered files, a bank line matching the same ledger line twice. To check the tests
themselves, I broke the code on purpose in seven ways (skip the balance check, allow double
reversal, accept floats, reuse a ledger line, ignore the date tolerance, allow reversing a
reversal, ignore `as_of`). The first pass missed one of them (line reuse), so I added tests
for it, and all seven are now caught.

## Limits (read these)

- Reconciliation is **greedy**: oldest bank line first, closest date wins. It does not search
  for a globally best pairing, so unusual cases (many equal amounts, a wide tolerance) can
  pair differently than a person would. It also matches only on amount and date, not on text.
- Single currency, no accounts hierarchy, no tax logic, no multi-user locking.
- The ledger lives in memory. `to_dict` / `from_dict` give you a JSON-friendly snapshot, and
  you provide the storage.
- This is a teaching-sized core, not an accounting product. Don't run a business's real books
  on it without review.

## AI assistance

This project was written with help from Claude (Anthropic). The test suite, including the
deliberate-break checks described above, is the evidence that it behaves as described.

## License

MIT
