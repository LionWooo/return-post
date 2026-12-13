"""Claiming and returning — the two legs, both signed by the party it belongs to.

`claim` is run with the recipient's own secret (kept in a wallet file outside the
repository). `return` is the payer taking back what nobody collected; the ledger
already allows it, this only submits the transaction.
"""
from __future__ import annotations

from datetime import datetime, timezone

from stellar_sdk import Keypair, Network, Server, TransactionBuilder


def _submit_claim(server: Server, signer: Keypair, balance_id: str, network_passphrase: str) -> str:
    account = server.load_account(signer.public_key)
    tx = (
        TransactionBuilder(
            source_account=account,
            network_passphrase=network_passphrase,
            base_fee=1000,
        )
        .append_claim_claimable_balance_op(balance_id=balance_id, source=signer.public_key)
        .set_timeout(60)
        .build()
    )
    tx.sign(signer)
    response = server.submit_transaction(tx)
    if not response.get("successful", True):
        raise RuntimeError(f"claim failed: {response}")
    return response["hash"]


def claim(server: Server, recipient: Keypair, balance_id: str,
          network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE) -> str:
    """The recipient collects. Fails on the ledger if the deadline has passed."""
    return _submit_claim(server, recipient, balance_id, network_passphrase)


def take_back(server: Server, payer: Keypair, balance_id: str,
              network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE) -> str:
    """The payer reclaims. Fails on the ledger if the recipient may still claim."""
    return _submit_claim(server, payer, balance_id, network_passphrase)


def mark_claimed(state: dict, ref: str, tx_hash: str) -> None:
    state["rows"][ref].update(
        claim_tx=tx_hash,
        claimed_at=datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
    )


def mark_returned(state: dict, ref: str, tx_hash: str) -> None:
    state["rows"][ref].update(
        return_tx=tx_hash,
        returned_at=datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
    )
