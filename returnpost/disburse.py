"""Creating the balances: one person, one transaction, one receipt.

Deliberately one transaction per row instead of one big batch. A batch saves a
few tenths of a cent in fees and costs the office the thing it actually needs
afterwards: a single transaction hash it can point at when one person asks
"where is my money?".
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

from . import plan, store
from .net import tx_link


def _balance_ids(server: Server, payer: str) -> set[str]:
    records = (
        server.claimable_balances()
        .for_sponsor(payer)
        .for_asset(Asset.native())
        .order(desc=True)
        .limit(200)
        .call()
    )["_embedded"]["records"]
    return {r["id"] for r in records}


def send_one(
    server: Server,
    payer: Keypair,
    condition: plan.Condition,
    network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE,
    timeout: int = 60,
) -> tuple[str, str]:
    """Submit one claimable balance. Returns (balance_id, tx_hash)."""
    before = _balance_ids(server, payer.public_key)
    account = server.load_account(payer.public_key)
    tx = (
        TransactionBuilder(
            source_account=account,
            network_passphrase=network_passphrase,
            base_fee=1000,
        )
        .append_create_claimable_balance_op(
            asset=Asset.native(),
            amount=condition.amount,
            claimants=condition.claimants(),
        )
        .set_timeout(timeout)
        .build()
    )
    tx.sign(payer)
    response = server.submit_transaction(tx)
    if not response.get("successful", True):
        raise RuntimeError(f"transaction was not successful: {response.get('hash')}")

    after = _balance_ids(server, payer.public_key)
    created = after - before
    if len(created) != 1:
        raise RuntimeError(
            f"expected exactly one new claimable balance, saw {len(created)} "
            f"(allowed: {before & after})"
        )
    return created.pop(), response["hash"]


def run(
    rows,
    payer: Keypair,
    state: dict,
    server: Server,
    dry_run: bool = False,
    network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE,
    log=print,
) -> dict:
    """Pay out every roster row that has no balance yet. Safe to rerun."""
    todo = store.pending(state, rows)
    skipped = len(rows) - len(todo)
    if skipped:
        log(f"skip {skipped} row(s) already sent — reruns never pay twice")
    for row in todo:
        condition = plan.for_row(row, payer.public_key)
        if dry_run:
            log(f"[dry-run] {row.ref}: {plan.describe(condition)}")
            continue
        balance_id, tx_hash = send_one(server, payer, condition, network_passphrase)
        store.record(
            state,
            row.ref,
            label=row.label,
            account=row.account,
            amount=condition.amount,
            claim_by=row.claim_by.isoformat(),
            balance_id=balance_id,
            create_tx=tx_hash,
            sent_at=datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
            note=row.note,
        )
        log(f"sent {row.ref:<14} {condition.amount:>12}  {tx_link(tx_hash)}")
    return state


def totals(rows) -> Decimal:
    return sum((r.amount for r in rows), Decimal(0))
