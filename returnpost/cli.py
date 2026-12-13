"""Command line: the four moves a payout office actually makes.

    roster-check  명단을 먼저 검사한다 (돈이 나가기 전)
    wallets       데모용 수령인 지갑을 만든다 (테스트넷)
    disburse      지급한다 (같은 명단을 다시 돌려도 두 번 나가지 않는다)
    claim         수령인이 찾아간다
    take-back     기한이 지난 건을 지급기관이 회수한다
    reconcile     대장을 갱신하고 확인한다
    dashboard     한 장짜리 보고서를 만든다
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from stellar_sdk import Keypair, Network

from . import claim as claim_mod
from . import disburse as disburse_mod
from . import plan, reconcile as rc, render, roster, store
from .net import server as make_server, tx_link

WALLET_PATH = Path("state/wallets.json")
STATE_PATH = Path("state/state.json")
DASHBOARD_PATH = Path("web/dashboard.html")


def _server():
    return make_server()


def _secret(args, env_name: str) -> Keypair:
    secret = os.environ.get(env_name)
    if not secret:
        raise SystemExit(f"set {env_name} (the key is never read from a file in the repository)")
    return Keypair.from_secret(secret)


def cmd_roster_check(args) -> int:
    rows = roster.load(args.roster)
    print(f"{len(rows)} row(s), total {roster.total(rows):,.2f}")
    for row in rows:
        print(f"  {row.ref:<14} {row.amount:>12,.2f}  until {row.claim_by:%Y-%m-%d %H:%M} KST")
    print("roster is payable")
    return 0


def cmd_wallets(args) -> int:
    if WALLET_PATH.exists() and not args.force:
        raise SystemExit(f"{WALLET_PATH} already exists — pass --force to replace (demo only)")
    wallets = {}
    count = args.count
    for index in range(count):
        kp = Keypair.random()
        wallets[f"recipient{index + 1}"] = {"public": kp.public_key, "secret": kp.secret}
    WALLET_PATH.parent.mkdir(parents=True, exist_ok=True)
    WALLET_PATH.write_text(json.dumps(wallets, indent=2) + "\n", encoding="utf-8")
    WALLET_PATH.chmod(0o600)
    print(f"wrote {len(wallets)} demo wallets to {WALLET_PATH} (git-ignored)")
    print(f"payer secret: export RETURNPOST_PAYER_SECRET=<S...>")
    return 0


def cmd_disburse(args) -> int:
    rows = roster.load(args.roster)
    payer = _secret(args, "RETURNPOST_PAYER_SECRET")
    if STATE_PATH.exists():
        state = store.load(STATE_PATH)
        if state.get("payer") != payer.public_key:
            raise SystemExit("state file belongs to a different payer — refusing to mix records")
    else:
        state = store.empty(payer.public_key, network="testnet")
    state["roster_digest"] = store.roster_digest(rows)
    disburse_mod.run(rows, payer, state, _server(), dry_run=args.dry_run)
    if not args.dry_run:
        store.save(state, STATE_PATH)
        print(f"state saved to {STATE_PATH}")
    return 0


def cmd_claim(args) -> int:
    state = store.load(STATE_PATH)
    row = state["rows"].get(args.ref)
    if not row:
        raise SystemExit(f"unknown ref {args.ref}")
    if not row.get("balance_id"):
        raise SystemExit(f"{args.ref} has no balance yet")
    wallets = json.loads(WALLET_PATH.read_text(encoding="utf-8"))
    wallet = wallets.get(args.wallet)
    if not wallet:
        raise SystemExit(f"no demo wallet named {args.wallet}")
    recipient = Keypair.from_secret(wallet["secret"])
    tx_hash = claim_mod.claim(_server(), recipient, row["balance_id"])
    claim_mod.mark_claimed(state, args.ref, tx_hash)
    store.save(state, STATE_PATH)
    print(f"{args.ref} collected — {tx_link(tx_hash)}")
    return 0


def cmd_take_back(args) -> int:
    state = store.load(STATE_PATH)
    payer = _secret(args, "RETURNPOST_PAYER_SECRET")
    row = state["rows"].get(args.ref)
    if not row:
        raise SystemExit(f"unknown ref {args.ref}")
    try:
        tx_hash = claim_mod.take_back(_server(), payer, row["balance_id"])
    except Exception as exc:  # the ledger refuses while the recipient may still claim
        raise SystemExit(f"the ledger refused the return: {exc}") from exc
    claim_mod.mark_returned(state, args.ref, tx_hash)
    store.save(state, STATE_PATH)
    print(f"{args.ref} returned — {tx_link(tx_hash)}")
    return 0


def cmd_reconcile(args) -> int:
    state = store.load(STATE_PATH)
    chain = rc.collect(_server(), state)
    findings = rc.classify(state, chain)
    print(f"{'ref':<14}{'status':<12}{'amount':>12}  settle")
    for f in findings:
        print(f"{f.ref:<14}{f.status:<12}{f.amount:>12}  {f.settle_tx or '-'}")
    print(rc.summary(findings))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(
            json.dumps([f.__dict__ for f in findings], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {args.json}")
    return 0


def cmd_dashboard(args) -> int:
    state = store.load(STATE_PATH)
    chain = rc.collect(_server(), state)
    findings = rc.classify(state, chain)
    path = render.write(args.out or DASHBOARD_PATH, render.render(state, findings))
    print(f"wrote {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="returnpost", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("roster-check", help="validate a roster before paying")
    p.add_argument("roster")
    p.set_defaults(func=cmd_roster_check)

    p = sub.add_parser("wallets", help="create demo recipient wallets (testnet)")
    p.add_argument("--count", type=int, default=4)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_wallets)

    p = sub.add_parser("disburse", help="create one claimable balance per roster row")
    p.add_argument("roster")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_disburse)

    p = sub.add_parser("claim", help="record a recipient collecting")
    p.add_argument("ref")
    p.add_argument("--wallet", default="recipient1")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("take-back", help="reclaim an expired balance")
    p.add_argument("ref")
    p.set_defaults(func=cmd_take_back)

    p = sub.add_parser("reconcile", help="compare the sheet with the ledger")
    p.add_argument("--json", default=None)
    p.set_defaults(func=cmd_reconcile)

    p = sub.add_parser("dashboard", help="write the one-page report")
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_dashboard)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
