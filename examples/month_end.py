"""A small business's month: post entries, import a bank statement, reconcile."""
import datetime as dt
from ledger_engine import Ledger, BankLine, reconcile, parse_amount as amt, format_cents as fmt

D = dt.date
led = Ledger()
for name, kind in [("Bank", "asset"), ("Revenue", "income"), ("Software", "expense"),
                   ("Rent", "expense"), ("Owner", "equity")]:
    led.add_account(name, kind)

led.post("1", D(2026, 1, 1), "Owner funds the business", [("Bank", amt("5000.00")), ("Owner", -amt("5000.00"))])
led.post("2", D(2026, 1, 6), "Client A invoice paid",    [("Bank", amt("1200.00")), ("Revenue", -amt("1200.00"))])
led.post("3", D(2026, 1, 9), "Accounting software",      [("Software", amt("49.99")), ("Bank", -amt("49.99"))])
led.post("4", D(2026, 1, 15), "Rent",                    [("Rent", amt("900.00")), ("Bank", -amt("900.00"))])
led.post("5", D(2026, 1, 20), "Client B (not yet paid)", [("Bank", amt("800.00")), ("Revenue", -amt("800.00"))])

statement = [
    BankLine(D(2026, 1, 1), amt("5000.00"), "DEPOSIT"),
    BankLine(D(2026, 1, 7), amt("1200.00"), "ACH CLIENT A"),      # 1 day late: still matches
    BankLine(D(2026, 1, 9), -amt("49.99"), "SAASCO"),
    BankLine(D(2026, 1, 15), -amt("900.00"), "RENT"),
    BankLine(D(2026, 1, 28), -amt("12.50"), "BANK FEE"),         # nobody recorded this
]

r = reconcile(led, "Bank", statement)
print(f"matched: {len(r.matched)}")
for b, eid in r.matched:
    print(f"  {b.date}  {fmt(b.amount):>9}  {b.description:<14} -> entry {eid}")
print("on the bank statement but not in the books:")
for b in r.unmatched_bank:
    print(f"  {b.date}  {fmt(b.amount):>9}  {b.description}")
print("in the books but not on the bank statement:")
for eid, d, a in r.unmatched_ledger:
    print(f"  {d}  {fmt(a):>9}  entry {eid}")

print("\ntrial balance (debit +, credit -):")
for name, bal in led.trial_balance().items():
    print(f"  {name:<9}{fmt(bal):>10}")
print(f"  {'TOTAL':<9}{fmt(sum(led.trial_balance().values())):>10}")
