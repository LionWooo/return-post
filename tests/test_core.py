"""Unit tests for the parts that must be right before any money moves.

The network is never touched here: `classify` and the roster checks are pure, and
the live round trip lives in `test_live_testnet.py`, which only runs on request.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from returnpost import plan, reconcile as rc, roster, store

KST = timezone(timedelta(hours=9))
PAYER = "GDW2VTV6ELW566M5XXQP4VNLG7NMUGEAXPJO3CAI4QQTN7ICOBX2ANY7"
RECIPIENT = "GAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAWHF"
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=KST)


def row(**overrides) -> roster.Row:
    base = dict(
        ref="RP-001",
        label="1인 가구 월동비",
        account=RECIPIENT,
        amount=Decimal("45.2500000"),
        claim_by=NOW + timedelta(days=14),
    )
    base.update(overrides)
    return roster.Row(**base)


class ClaimByParsingTest(unittest.TestCase):
    def test_bare_date_ends_the_day_in_korea_time(self):
        parsed = roster.parse_claim_by("2026-12-29")
        self.assertEqual(parsed.hour, 23)
        self.assertEqual(parsed.minute, 59)
        self.assertEqual(parsed.utcoffset(), timedelta(hours=9))

    def test_datetime_with_minutes(self):
        parsed = roster.parse_claim_by("2026-12-29 18:30")
        self.assertEqual((parsed.month, parsed.day, parsed.hour, parsed.minute), (12, 29, 18, 30))

    def test_dotted_and_slashed_dates_are_accepted(self):
        self.assertIsNotNone(roster.parse_claim_by("2026.12.29"))
        self.assertIsNotNone(roster.parse_claim_by("2026/12/29"))

    def test_garbage_is_rejected_rather_than_guessed(self):
        for bad in ("", None, "다음 주", "2026-13-45 99:99"):
            self.assertIsNone(roster.parse_claim_by(bad), bad)


class RosterCheckTest(unittest.TestCase):
    def test_a_clean_row_has_no_problems(self):
        self.assertEqual(roster.check([row()], now=NOW), [])

    def test_duplicate_ref_is_reported(self):
        problems = roster.check([row(), row(label="다른 사람")], now=NOW)
        self.assertTrue(any("duplicate ref" in p for p in problems), problems)

    def test_past_deadline_blocks_the_payout(self):
        problems = roster.check([row(claim_by=NOW - timedelta(minutes=1))], now=NOW)
        self.assertTrue(any("has already passed" in p for p in problems), problems)

    def test_invalid_account_is_caught_before_paying(self):
        problems = roster.check([row(account="not-a-key")], now=NOW)
        self.assertTrue(any("not a Stellar public key" in p for p in problems), problems)

    def test_amount_must_be_positive_and_precise(self):
        problems = roster.check(
            [row(amount=Decimal("0")), row(ref="RP-002", amount=Decimal("1.00000001"))], now=NOW
        )
        self.assertTrue(any("greater than zero" in p for p in problems), problems)
        self.assertTrue(any("more than 7 decimals" in p for p in problems), problems)

    def test_duplicate_amounts_are_allowed(self):
        rows = [row(), row(ref="RP-002")]
        self.assertEqual(roster.check(rows, now=NOW), [])


class ConditionTest(unittest.TestCase):
    def test_recipient_claims_before_and_payer_after(self):
        condition = plan.for_row(row(), PAYER)
        recipient, payer = condition.claimants()
        self.assertEqual(recipient.destination, RECIPIENT)
        self.assertEqual(recipient.predicate.abs_before, condition.claim_by_unix)
        self.assertEqual(payer.destination, PAYER)
        self.assertEqual(payer.predicate.not_predicate.abs_before, condition.claim_by_unix)

    def test_amount_uses_seven_decimals(self):
        condition = plan.for_row(row(amount=Decimal("3")), PAYER)
        self.assertEqual(condition.amount, "3.0000000")

    def test_description_names_the_deadline_in_korea_time(self):
        condition = plan.for_row(row(claim_by=datetime(2026, 12, 29, 18, 0, tzinfo=KST)), PAYER)
        self.assertIn("2026-12-29 18:00 KST", plan.describe(condition))


class IdempotencyTest(unittest.TestCase):
    def test_pending_skips_rows_that_already_have_a_balance(self):
        state = store.empty(PAYER)
        rows = [row(), row(ref="RP-002")]
        store.record(state, "RP-001", balance_id="00000000deadbeef")
        self.assertEqual([r.ref for r in store.pending(state, rows)], ["RP-002"])

    def test_roster_digest_changes_with_the_sheet(self):
        first = store.roster_digest([row()])
        second = store.roster_digest([row(amount=Decimal("45.2500001"))])
        self.assertNotEqual(first, second)


class ReconcileTest(unittest.TestCase):
    def _state(self):
        state = store.empty(PAYER)
        for ref in ("RP-001", "RP-002", "RP-003", "RP-004"):
            store.record(
                state,
                ref,
                label=ref,
                account=RECIPIENT,
                amount="10.0000000",
                claim_by=(NOW + timedelta(days=3)).isoformat(),
                balance_id=f"00000000{ref[-1] * 8}",
                create_tx=f"tx-create-{ref}",
            )
        return state

    def test_states_are_read_from_public_chain_facts(self):
        state = self._state()
        chain = {
            "RP-001": rc.ChainFacts(balance_exists=True, onchain_amount="10.0000000"),
            "RP-002": rc.ChainFacts(balance_exists=False, recipient_claim_tx="tx-claim-2"),
            "RP-003": rc.ChainFacts(balance_exists=False, payer_claim_tx="tx-back-3"),
            "RP-004": rc.ChainFacts(balance_exists=False),
        }
        findings = {f.ref: f for f in rc.classify(state, chain, now=NOW.astimezone(timezone.utc))}
        self.assertEqual(findings["RP-001"].status, rc.OPEN)
        self.assertEqual(findings["RP-002"].status, rc.COLLECTED)
        self.assertEqual(findings["RP-003"].status, rc.RETURNED)
        self.assertEqual(findings["RP-004"].status, rc.UNSETTLED)
        self.assertEqual(findings["RP-002"].settle_tx, "tx-claim-2")
        self.assertEqual(findings["RP-003"].settle_tx, "tx-back-3")

    def test_expired_is_separated_from_open(self):
        state = self._state()
        later = NOW + timedelta(days=10)
        chain = {"RP-001": rc.ChainFacts(balance_exists=True, onchain_amount="10.0000000")}
        row_facts = dict(chain)
        findings = {f.ref: f for f in rc.classify(state, row_facts, now=later.astimezone(timezone.utc))}
        self.assertEqual(findings["RP-001"].status, rc.EXPIRED)

    def test_amount_mismatch_is_surfaced_not_ignored(self):
        state = self._state()
        chain = {"RP-001": rc.ChainFacts(balance_exists=True, onchain_amount="9.0")}
        findings = {f.ref: f for f in rc.classify(state, chain, now=NOW.astimezone(timezone.utc))}
        self.assertTrue(any("≠" in n for n in findings["RP-001"].notes))

    def test_unpaid_row_is_missing_not_counted(self):
        state = self._state()
        state["rows"]["RP-009"] = {"label": "x", "account": RECIPIENT, "amount": "1.0000000"}
        findings = {f.ref: f for f in rc.classify(state, {}, now=NOW.astimezone(timezone.utc))}
        self.assertEqual(findings["RP-009"].status, rc.MISSING)

    def test_summary_counts_every_status(self):
        state = self._state()
        findings = rc.classify(state, {}, now=NOW.astimezone(timezone.utc))
        counts = rc.summary(findings)
        self.assertEqual(counts[rc.UNSETTLED], 4)  # balance recorded, chain says gone, no claim op
        self.assertEqual(sum(counts.values()), 4)


if __name__ == "__main__":
    unittest.main()
