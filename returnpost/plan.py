"""Turning a roster row into the two conditions that live on the ledger.

For each person the payer creates one claimable balance with two claimants:

* the person, who may claim until `claim_by`
* the payer, who may claim only after `claim_by`

The second condition is written as NOT(before `claim_by`), so it becomes true the
moment the first stops being true. There is no gap and no overlap, which means
the return needs no watcher process: if nobody collects, the payer's own balance
is already allowed to take it back, and anyone else's attempt fails on the ledger.
"""
from __future__ import annotations

from dataclasses import dataclass

from stellar_sdk.operation.create_claimable_balance import Claimant, ClaimPredicate

from .roster import Row


@dataclass(frozen=True)
class Condition:
    """What the ledger is asked to enforce for one row."""

    ref: str
    recipient: str
    payer: str
    amount: str
    claim_by_unix: int

    def claimants(self) -> list[Claimant]:
        before = ClaimPredicate.predicate_before_absolute_time(self.claim_by_unix)
        return [
            Claimant(destination=self.recipient, predicate=before),
            Claimant(destination=self.payer, predicate=ClaimPredicate.predicate_not(before)),
        ]


def amount_str(value) -> str:
    """Stellar amounts are strings with at most 7 decimals."""
    return f"{value:.7f}"


def for_row(row: Row, payer: str) -> Condition:
    return Condition(
        ref=row.ref,
        recipient=row.account,
        payer=payer,
        amount=amount_str(row.amount),
        claim_by_unix=row.claim_by_unix(),
    )


def describe(condition: Condition) -> str:
    """One sentence a caseworker can read to a person on the phone."""
    from datetime import datetime

    from .roster import KST

    when = datetime.fromtimestamp(condition.claim_by_unix, tz=KST)
    return (
        f"{condition.amount} is held for {condition.recipient[:6]}… until "
        f"{when:%Y-%m-%d %H:%M} KST; after that it can only go back to the payer."
    )
