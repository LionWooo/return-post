"""Reconciling the office's sheet against what the ledger says.

The interesting part of a payout is not the send; it is the morning after, when
someone asks "who still has not collected, and what has come back?". That answer
is assembled here from public ledger data only — the payer's own account history
and each recipient's, which anyone can read — so the report is checkable by an
auditor who has nothing but the reference and the transaction hashes.

`classify` is pure: chain facts in, statuses out, no network. `collect` is the
only part that talks to Horizon.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from stellar_sdk import Server

OPEN = "open"            # money is theirs and the deadline has not passed
EXPIRED = "expired"      # deadline passed, still uncollected, payer may take it back
COLLECTED = "collected"  # the person took it
RETURNED = "returned"    # it came back to the payer
UNSETTLED = "unsettled"  # gone from the ledger, no claim found yet
MISSING = "missing"      # no balance was ever created for this row

LEGEND = {
    OPEN: "받을 수 있음 (기한 전)",
    EXPIRED: "기한 지남 · 회수 가능",
    COLLECTED: "수령 완료",
    RETURNED: "반환 완료",
    UNSETTLED: "확인 안 됨",
    MISSING: "지급 전",
}


@dataclass
class ChainFacts:
    """What the ledger says about one row, gathered without any secret."""

    balance_exists: bool = False
    onchain_amount: str | None = None
    payer_claim_tx: str | None = None
    recipient_claim_tx: str | None = None


@dataclass
class Finding:
    ref: str
    label: str
    account: str
    amount: str
    claim_by: str | None
    status: str
    create_tx_name: str | None = None
    create_tx: str | None = None
    settle_tx: str | None = None
    balance_id: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def amount_ok(self) -> bool:
        return True


def classify_row(row: dict, facts: ChainFacts, now: datetime) -> tuple[str, list[str]]:
    notes: list[str] = []
    if not row.get("balance_id"):
        return MISSING, notes
    if facts.balance_exists:
        if facts.onchain_amount and row.get("amount") and Decimal(facts.onchain_amount) != Decimal(row["amount"]):
            notes.append(f"장부 금액 {facts.onchain_amount} ≠ 명단 금액 {row['amount']}")
        deadline = _parse(row.get("claim_by"))
        if deadline and now >= deadline:
            return EXPIRED, notes
        return OPEN, notes
    if facts.payer_claim_tx:
        return RETURNED, notes
    if facts.recipient_claim_tx:
        return COLLECTED, notes
    if row.get("claim_tx"):
        return COLLECTED, notes
    if row.get("return_tx"):
        return RETURNED, notes
    notes.append("장부에 없고 수령·반환 기록도 아직 보이지 않음")
    return UNSETTLED, notes


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def classify(state: dict, chain: dict[str, ChainFacts], now: datetime | None = None) -> list[Finding]:
    now = now or datetime.now(tz=timezone.utc)
    findings: list[Finding] = []
    for ref, row in state["rows"].items():
        facts = chain.get(ref, ChainFacts())
        status, notes = classify_row(row, facts, now)
        settle = facts.payer_claim_tx if status == RETURNED else (
            facts.recipient_claim_tx if status == COLLECTED else None
        ) or row.get("claim_tx") or row.get("return_tx")
        findings.append(
            Finding(
                ref=ref,
                label=row.get("label", ""),
                account=row.get("account", ""),
                amount=row.get("amount", ""),
                claim_by=row.get("claim_by"),
                status=status,
                create_tx=row.get("create_tx"),
                settle_tx=settle,
                balance_id=row.get("balance_id"),
                notes=notes,
            )
        )
    order = {OPEN: 0, EXPIRED: 1, COLLECTED: 2, RETURNED: 3, UNSETTLED: 4, MISSING: 5}
    return sorted(findings, key=lambda f: (order.get(f.status, 9), f.ref))


def summary(findings: list[Finding]) -> dict[str, int]:
    counts = {status: 0 for status in LEGEND}
    for finding in findings:
        counts[finding.status] = counts.get(finding.status, 0) + 1
    return counts


# --------------------------------------------------------------------------- IO


def _claim_ops(server: Server, account: str, limit: int = 200) -> dict[str, str]:
    """balance_id → tx hash for every claim this account has submitted."""
    found: dict[str, str] = {}
    try:
        page = server.operations().for_account(account).order(desc=True).limit(limit).call()
    except Exception:  # account not funded yet, or Horizon hiccup: not evidence either way
        return found
    for op in page["_embedded"]["records"]:
        if op.get("type") == "claim_claimable_balance" and op.get("balance_id"):
            found[op["balance_id"]] = op.get("transaction_hash")
    return found


def collect(server: Server, state: dict, limit: int = 200) -> dict[str, ChainFacts]:
    """Gather public chain facts for every row in the state."""
    payer = state["payer"]
    payer_claims = _claim_ops(server, payer, limit)
    recipient_claims: dict[str, dict[str, str]] = {}
    chain: dict[str, ChainFacts] = {}
    for ref, row in state["rows"].items():
        balance_id = row.get("balance_id")
        facts = ChainFacts()
        if balance_id:
            try:
                record = server.claimable_balances().claimable_balance(balance_id).call()
                facts.balance_exists = True
                facts.onchain_amount = record.get("amount")
            except Exception:
                facts.balance_exists = False
            facts.payer_claim_tx = payer_claims.get(balance_id)
            account = row.get("account")
            if account and not facts.balance_exists and not facts.payer_claim_tx:
                if account not in recipient_claims:
                    recipient_claims[account] = _claim_ops(server, account, limit)
                facts.recipient_claim_tx = recipient_claims[account].get(balance_id)
        chain[ref] = facts
    return chain
