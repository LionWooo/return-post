"""Horizon access and explorer links.

Everything network-facing lives here so tests can run with a fake server object.
"""
from __future__ import annotations

import os

from stellar_sdk import Server

DEFAULT_HORIZON = "https://horizon-testnet.stellar.org"
DEFAULT_EXPLORER = "https://stellar.expert/explorer/testnet"


def horizon_url() -> str:
    return os.environ.get("RETURNPOST_HORIZON", DEFAULT_HORIZON)


def server() -> Server:
    return Server(horizon_url=horizon_url())


def explorer_base() -> str:
    return os.environ.get("RETURNPOST_EXPLORER", DEFAULT_EXPLORER)


def tx_link(tx_hash: str | None) -> str | None:
    if not tx_hash:
        return None
    return f"{explorer_base()}/tx/{tx_hash}"


def balance_link(balance_id: str | None) -> str | None:
    if not balance_id:
        return None
    return f"{explorer_base()}/claimable_balance/{balance_id}"


def account_link(account: str | None) -> str | None:
    if not account:
        return None
    return f"{explorer_base()}/account/{account}"
