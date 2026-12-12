import dataclasses
import datetime as dt
import random
import unittest

from ledger_engine import (BankLine, Ledger, LedgerError, format_cents,
                           parse_amount, reconcile)

D = dt.date


def make_ledger():
    led = Ledger()
    led.add_account("Bank", "asset")
    led.add_account("Revenue", "income")
    led.add_account("Software", "expense")
    led.add_account("Loan", "liability")
    led.add_account("Owner", "equity")
    return led


class MoneyTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_amount("12.34"), 1234)
        self.assertEqual(parse_amount("-0.05"), -5)
        self.assertEqual(parse_amount("100"), 10000)
        self.assertEqual(parse_amount(" 7.5 "), 750)

    def test_float_trap_is_avoided(self):
        # the classic: floats say 0.1 + 0.2 != 0.3. Cents add exactly.
        self.assertNotEqual(0.1 + 0.2, 0.3)
        self.assertEqual(parse_amount("0.10") + parse_amount("0.20"), parse_amount("0.30"))

    def test_rejects_bad_input(self):
        for bad in ("1.234", "abc", "", "NaN", "Infinity", "1,000.00"):
            with self.assertRaises(ValueError, msg=bad):
                parse_amount(bad)
        with self.assertRaises(TypeError):
            parse_amount(12.34)

    def test_format_roundtrip(self):
        for s in ("0.00", "12.34", "-0.05", "1000000.99"):
            self.assertEqual(format_cents(parse_amount(s)), s)
        with self.assertRaises(TypeError):
            format_cents(1.5)


class PostingTests(unittest.TestCase):
    def test_balanced_entry_is_accepted(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "Client pays", [("Bank", 5000), ("Revenue", -5000)])
        self.assertEqual(led.balance("Bank"), 5000)
        self.assertEqual(led.natural_balance("Revenue"), 5000)

    def test_unbalanced_entry_is_rejected_and_leaves_no_trace(self):
        led = make_ledger()
        with self.assertRaises(LedgerError):
            led.post("e1", D(2026, 1, 5), "bad", [("Bank", 5000), ("Revenue", -4999)])
        self.assertEqual(led.entries, ())
        self.assertEqual(led.balance("Bank"), 0)

    def test_rejects_floats_bools_zero_unknown_and_short_entries(self):
        led = make_ledger()
        bad_cases = [
            [("Bank", 50.0), ("Revenue", -50.0)],
            [("Bank", True), ("Revenue", -1)],
            [("Bank", 0), ("Revenue", 0)],
            [("Bank", 100), ("Nowhere", -100)],
            [("Bank", 0)],
            [],
        ]
        for lines in bad_cases:
            with self.assertRaises(LedgerError, msg=str(lines)):
                led.post("x", D(2026, 1, 1), "bad", lines)
        self.assertEqual(led.entries, ())

    def test_rejects_bad_id_and_dates(self):
        led = make_ledger()
        ok = [("Bank", 1), ("Revenue", -1)]
        led.post("e1", D(2026, 1, 1), "ok", ok)
        with self.assertRaises(LedgerError):
            led.post("e1", D(2026, 1, 2), "dup", ok)
        with self.assertRaises(LedgerError):
            led.post("", D(2026, 1, 2), "empty id", ok)
        with self.assertRaises(LedgerError):
            led.post("e2", dt.datetime(2026, 1, 2), "datetime not date", ok)
        with self.assertRaises(LedgerError):
            led.post("e3", "2026-01-02", "string date", ok)

    def test_account_rules(self):
        led = make_ledger()
        with self.assertRaises(LedgerError):
            led.add_account("Bank", "asset")
        with self.assertRaises(LedgerError):
            led.add_account("X", "banana")

    def test_entries_are_immutable(self):
        led = make_ledger()
        e = led.post("e1", D(2026, 1, 5), "x", [("Bank", 100), ("Revenue", -100)])
        with self.assertRaises(dataclasses.FrozenInstanceError):
            e.description = "tampered"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            e.lines[0].amount = 999
        with self.assertRaises(TypeError):
            e.lines[0] = None  # tuple
        self.assertEqual(led.balance("Bank"), 100)

    def test_posting_does_not_keep_a_reference_to_the_callers_list(self):
        led = make_ledger()
        lines = [("Bank", 100), ("Revenue", -100)]
        led.post("e1", D(2026, 1, 5), "x", lines)
        lines.append(("Bank", 999))
        lines[0] = ("Bank", 5)
        self.assertEqual(led.balance("Bank"), 100)


class ReversalTests(unittest.TestCase):
    def test_reversal_nets_to_zero_and_keeps_history(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "oops", [("Software", 2500), ("Bank", -2500)])
        led.reverse("e1", "e1-rev", D(2026, 1, 6))
        self.assertEqual(led.balance("Software"), 0)
        self.assertEqual(led.balance("Bank"), 0)
        self.assertEqual(len(led.entries), 2)
        self.assertEqual(led.entry("e1-rev").reverses, "e1")

    def test_cannot_reverse_twice_or_reverse_a_reversal_or_unknown(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "x", [("Bank", 100), ("Revenue", -100)])
        led.reverse("e1", "r1", D(2026, 1, 6))
        with self.assertRaises(LedgerError):
            led.reverse("e1", "r2", D(2026, 1, 7))
        with self.assertRaises(LedgerError):
            led.reverse("r1", "r3", D(2026, 1, 7))
        with self.assertRaises(LedgerError):
            led.reverse("nope", "r4", D(2026, 1, 7))

    def test_cannot_backdate_a_reversal(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "x", [("Bank", 100), ("Revenue", -100)])
        with self.assertRaises(LedgerError):
            led.reverse("e1", "r1", D(2026, 1, 4))
        self.assertEqual(len(led.entries), 1)

    def test_failed_reversal_leaves_original_reversible(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "x", [("Bank", 100), ("Revenue", -100)])
        with self.assertRaises(LedgerError):
            led.reverse("e1", "e1", D(2026, 1, 6))  # duplicate id
        led.reverse("e1", "r1", D(2026, 1, 6))      # still works
        self.assertEqual(led.balance("Bank"), 0)


class ReportTests(unittest.TestCase):
    def test_as_of_filters_by_date(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "a", [("Bank", 100), ("Revenue", -100)])
        led.post("e2", D(2026, 2, 5), "b", [("Bank", 200), ("Revenue", -200)])
        self.assertEqual(led.balance("Bank", as_of=D(2026, 1, 31)), 100)
        self.assertEqual(led.balance("Bank", as_of=D(2026, 2, 5)), 300)
        self.assertEqual(led.balance("Bank", as_of=D(2025, 12, 31)), 0)

    def test_natural_balance_signs(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 1), "owner funds", [("Bank", 10000), ("Owner", -10000)])
        led.post("e2", D(2026, 1, 2), "loan", [("Bank", 5000), ("Loan", -5000)])
        self.assertEqual(led.natural_balance("Owner"), 10000)
        self.assertEqual(led.natural_balance("Loan"), 5000)
        self.assertEqual(led.natural_balance("Bank"), 15000)

    def test_trial_balance_always_sums_to_zero_property(self):
        # Random valid entries, random reversals: the books must always balance.
        rng = random.Random(123)
        led = make_ledger()
        names = list(led.accounts)
        posted = []
        for i in range(300):
            k = rng.randint(2, 5)
            accts = [rng.choice(names) for _ in range(k)]
            amts = [rng.randint(-100000, 100000) or 1 for _ in range(k - 1)]
            amts.append(-sum(amts))
            if amts[-1] == 0:
                continue
            try:
                led.post(f"e{i}", D(2026, 1, 1) + dt.timedelta(days=i % 90), "r",
                         list(zip(accts, amts)))
                posted.append(f"e{i}")
            except LedgerError:
                self.fail("valid random entry rejected")
            if posted and rng.random() < 0.2:
                target = rng.choice(posted)
                try:
                    led.reverse(target, f"rev-{target}-{i}", D(2026, 6, 1))
                except LedgerError:
                    pass  # already reversed is fine
            self.assertEqual(sum(led.trial_balance().values()), 0)
        self.assertEqual(sum(led.trial_balance(as_of=D(2026, 2, 1)).values()), 0)


class PersistenceTests(unittest.TestCase):
    def test_roundtrip_preserves_everything(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "a", [("Bank", 100), ("Revenue", -100)])
        led.reverse("e1", "r1", D(2026, 1, 6))
        led.post("e2", D(2026, 2, 5), "b", [("Software", 70), ("Bank", -70)])
        copy = Ledger.from_dict(led.to_dict())
        self.assertEqual(copy.entries, led.entries)
        self.assertEqual(copy.trial_balance(), led.trial_balance())

    def test_tampered_data_is_rejected_on_load(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "a", [("Bank", 100), ("Revenue", -100)])
        data = led.to_dict()
        data["entries"][0]["lines"][0][1] = 101  # break the balance
        with self.assertRaises(LedgerError):
            Ledger.from_dict(data)

    def test_fake_reversal_is_rejected_on_load(self):
        led = make_ledger()
        led.post("e1", D(2026, 1, 5), "a", [("Bank", 100), ("Revenue", -100)])
        data = led.to_dict()
        data["entries"].append({"id": "x", "date": "2026-01-06", "description": "fake",
                                "lines": [["Bank", 50], ["Revenue", -50]], "reverses": "e1"})
        with self.assertRaises(LedgerError):
            Ledger.from_dict(data)


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.led = make_ledger()
        self.led.post("e1", D(2026, 1, 5), "client A", [("Bank", 5000), ("Revenue", -5000)])
        self.led.post("e2", D(2026, 1, 10), "software", [("Software", 2000), ("Bank", -2000)])

    def test_exact_and_within_tolerance(self):
        bank = [BankLine(D(2026, 1, 5), 5000), BankLine(D(2026, 1, 12), -2000)]
        r = reconcile(self.led, "Bank", bank, tolerance_days=3)
        self.assertTrue(r.is_clean)
        self.assertEqual([eid for _, eid in r.matched], ["e1", "e2"])

    def test_outside_tolerance_is_unmatched_on_both_sides(self):
        bank = [BankLine(D(2026, 1, 5), 5000), BankLine(D(2026, 1, 20), -2000)]
        r = reconcile(self.led, "Bank", bank, tolerance_days=3)
        self.assertEqual(len(r.matched), 1)
        self.assertEqual(r.unmatched_bank, (bank[1],))
        self.assertEqual(r.unmatched_ledger, (("e2", D(2026, 1, 10), -2000),))

    def test_wrong_amount_is_flagged(self):
        r = reconcile(self.led, "Bank", [BankLine(D(2026, 1, 5), 5001)])
        self.assertEqual(len(r.unmatched_bank), 1)
        self.assertEqual(len(r.unmatched_ledger), 2)

    def test_matching_is_one_to_one(self):
        led = make_ledger()
        led.post("a", D(2026, 3, 1), "x", [("Bank", 100), ("Revenue", -100)])
        led.post("b", D(2026, 3, 2), "y", [("Bank", 100), ("Revenue", -100)])
        two = [BankLine(D(2026, 3, 1), 100), BankLine(D(2026, 3, 2), 100)]
        r = reconcile(led, "Bank", two)
        self.assertTrue(r.is_clean)
        self.assertEqual({eid for _, eid in r.matched}, {"a", "b"})
        one = reconcile(led, "Bank", [BankLine(D(2026, 3, 1), 100)])
        self.assertEqual(len(one.matched), 1)
        self.assertEqual(len(one.unmatched_ledger), 1)

    def test_one_ledger_line_cannot_match_two_bank_lines(self):
        led = make_ledger()
        led.post("only", D(2026, 3, 1), "x", [("Bank", 100), ("Revenue", -100)])
        twice = [BankLine(D(2026, 3, 1), 100), BankLine(D(2026, 3, 1), 100)]
        r = reconcile(led, "Bank", twice)
        self.assertEqual(len(r.matched), 1)
        self.assertEqual(len(r.unmatched_bank), 1)  # a duplicate bank line is flagged

    def test_identical_ledger_lines_are_each_used_once(self):
        led = make_ledger()
        led.post("a", D(2026, 3, 1), "x", [("Bank", 100), ("Revenue", -100)])
        led.post("b", D(2026, 3, 1), "y", [("Bank", 100), ("Revenue", -100)])
        twice = [BankLine(D(2026, 3, 1), 100), BankLine(D(2026, 3, 1), 100)]
        r = reconcile(led, "Bank", twice)
        self.assertTrue(r.is_clean)
        self.assertEqual({eid for _, eid in r.matched}, {"a", "b"})

    def test_closest_date_wins(self):
        led = make_ledger()
        led.post("far", D(2026, 3, 1), "x", [("Bank", 100), ("Revenue", -100)])
        led.post("near", D(2026, 3, 4), "y", [("Bank", 100), ("Revenue", -100)])
        r = reconcile(led, "Bank", [BankLine(D(2026, 3, 5), 100)], tolerance_days=5)
        self.assertEqual(r.matched[0][1], "near")

    def test_is_deterministic_and_does_not_mutate(self):
        bank = [BankLine(D(2026, 1, 12), -2000), BankLine(D(2026, 1, 5), 5000)]
        before = self.led.entries
        r1 = reconcile(self.led, "Bank", bank)
        r2 = reconcile(self.led, "Bank", bank)
        self.assertEqual(r1, r2)
        self.assertEqual(self.led.entries, before)

    def test_bad_arguments(self):
        with self.assertRaises(LedgerError):
            reconcile(self.led, "Nope", [])
        with self.assertRaises(ValueError):
            reconcile(self.led, "Bank", [], tolerance_days=-1)


if __name__ == "__main__":
    unittest.main()
