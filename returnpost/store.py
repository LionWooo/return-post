"""The office's own record of what it sent and what came back.

This file is not the source of truth about money — the ledger is. It is the
office's mapping from "case 2026-0042" to a specific claimable balance, so that
a rerun of the same roster cannot pay anyone twice and a lookup can start from
the reference the office already has.

Secrets never live here: only public keys, balance ids and transaction hashes.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path("state/state.json")


def empty(payer: str, network: str = "testnet") -> dict:
    return {
        "product": "return-post",
        "version": 1,
        "network": network,
        "payer": payer,
        "created_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "rows": {},
    }


def load(path: str | Path = DEFAULT_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no state at {path} — run `disburse` first")
    return json.loads(path.read_text(encoding="utf-8"))


def save(state: dict, path: str | Path = DEFAULT_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def roster_digest(rows) -> str:
    """Short fingerprint of a roster, so an office can tell two sheets apart."""
    payload = "\n".join(f"{r.ref}|{r.account}|{r.amount}|{r.claim_by.isoformat()}" for r in rows)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def pending(state: dict, rows) -> list:
    """Rows that have no balance yet. Already-paid refs are skipped, not changed."""
    return [r for r in rows if not state["rows"].get(r.ref, {}).get("balance_id")]


def record(state: dict, ref: str, **fields) -> dict:
    row = state["rows"].setdefault(ref, {})
    row.update({k: v for k, v in fields.items() if v is not None})
    return row
