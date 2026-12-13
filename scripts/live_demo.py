"""End-to-end run on Stellar testnet — the evidence behind the submission.

Does the whole office day in about two minutes:

  1. makes a payer and four recipients, funds them from friendbot
  2. pays out a four-row roster (one transaction per person)
  3. shows two people collecting, and a stranger being refused
  4. lets one deadline pass, shows the person now being refused too,
     and the payer taking the money back
  5. leaves one person still able to collect, then writes the report

Everything it prints that matters is saved to `evidence/onchain.json`, so a
judge can check each transaction without running the demo.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from stellar_sdk import Keypair, Network

from returnpost import claim as claim_mod
from returnpost import disburse as disburse_mod
from returnpost import plan, reconcile as rc, render, roster, store
from returnpost.net import explorer_base, server as make_server, tx_link

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
FRIENDBOT = "https://friendbot.stellar.org/?addr={}"
UA = "Mozilla/5.0 (compatible; return-post-demo)"


def fund(public_key: str, tries: int = 5) -> str:
    for attempt in range(1, tries + 1):
        try:
            req = urllib.request.Request(FRIENDBOT.format(public_key), headers={"User-Agent": UA})
            payload = json.load(urllib.request.urlopen(req, timeout=45))
            return payload.get("hash", "")
        except urllib.error.HTTPError as exc:
            if exc.code == 400:  # already funded
                return ""
            if attempt == tries:
                raise
            time.sleep(2 * attempt)
    return ""


def expect_refusal(label: str, fn) -> dict:
    """Run something the ledger must refuse, and keep the refusal as evidence."""
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the result code is the evidence
        codes = _result_codes(exc)
        print(f"  \u2713 {label}: refused — {codes}")
        return {"case": label, "refused": True, "result_codes": codes}
    raise SystemExit(f"\u2717 {label}: the ledger allowed something it should not have")


def _result_codes(exc: Exception) -> str:
    """The ledger's own words: e.g. op_does_not_claim_this_balance."""
    for candidate in [getattr(exc, "response", None), *exc.args]:
        if candidate is None or not hasattr(candidate, "json"):
            continue
        try:
            body = candidate.json()
        except Exception:  # noqa: BLE001
            continue
        codes = (body.get("extras") or {}).get("result_codes") or {}
        if codes:
            ops = codes.get("operations") or []
            label = f"{codes.get('transaction', '')}: " if ops else ""
            return label + ", ".join(ops) if ops else json.dumps(codes, ensure_ascii=False)
    return str(exc).splitlines()[0][:200]


def main() -> int:
    server = make_server()
    print(f"horizon {server.horizon_url}")

    payer = Keypair.random()
    recipients = [Keypair.random() for _ in range(4)]
    print(f"payer {payer.public_key}")
    fund(payer.public_key)
    for kp in recipients:
        fund(kp.public_key)
        print(f"recipient {kp.public_key}")

    now = datetime.now(tz=KST)
    roster_path = ROOT / "data" / "roster_demo.csv"
    roster_path.parent.mkdir(parents=True, exist_ok=True)
    rows_text = ["ref,label,account,amount,claim_by,note"]
    specs = [
        ("RP-001", "생활안정 지원 A", recipients[0], "45.2500000", now + timedelta(days=7), "문자 안내 발송"),
        ("RP-002", "생활안정 지원 B", recipients[1], "18.0000000", now + timedelta(days=7), ""),
        ("RP-003", "긴급 생계비 C", recipients[2], "62.4000000", now + timedelta(seconds=90), "기한 짧음 — 반환 시연"),
        ("RP-004", "긴급 생계비 D", recipients[3], "9.9900000", now + timedelta(days=7), "아직 미수령"),
    ]
    for ref, label, kp, amount, until, note in specs:
        rows_text.append(f"{ref},{label},{kp.public_key},{amount},{until:%Y-%m-%d %H:%M},{note}")
    roster_path.write_text("\n".join(rows_text) + "\n", encoding="utf-8")
    print(f"wrote {roster_path}")

    rows = roster.load(roster_path)
    print(f"roster-check: {len(rows)} rows, total {roster.total(rows):,.2f} XLM")

    state_path = ROOT / "state" / "state.json"
    if state_path.exists():
        state_path.unlink()
    state = store.empty(payer.public_key, network="testnet")
    state["roster_digest"] = store.roster_digest(rows)

    print("\n[1] disburse")
    disburse_mod.run(rows, payer, state, server)
    store.save(state, state_path)

    print("\n[2] rerun the same roster — nothing should be sent twice")
    before = {ref: row.get("create_tx") for ref, row in state["rows"].items()}
    disburse_mod.run(rows, payer, state, server)
    after = {ref: row.get("create_tx") for ref, row in state["rows"].items()}
    assert before == after, "rerun changed a transaction hash"
    print("  ✓ rerun sent nothing new (same transaction hashes)")

    print("\n[3] claims")
    refusals = []
    refusals.append(
        expect_refusal(
            "stranger claims RP-001",
            lambda: claim_mod.claim(server, recipients[3], state["rows"]["RP-001"]["balance_id"]),
        )
    )
    for index, ref in enumerate(("RP-001", "RP-002")):
        balance_id = state["rows"][ref]["balance_id"]
        tx_hash = claim_mod.claim(server, recipients[index], balance_id)
        claim_mod.mark_claimed(state, ref, tx_hash)
        print(f"  collected {ref} — {tx_link(tx_hash)}")
    store.save(state, state_path)

    print("\n[4] wait for the short deadline on RP-003 to pass")
    deadline = datetime.fromisoformat(state["rows"]["RP-003"]["claim_by"])
    while datetime.now(tz=timezone.utc) < deadline:
        left = int((deadline - datetime.now(tz=timezone.utc)).total_seconds())
        print(f"  {left}s left", end="\r", flush=True)
        time.sleep(5)
    print("  deadline passed" + " " * 20)

    refusals.append(
        expect_refusal(
            "recipient claims RP-003 after its deadline",
            lambda: claim_mod.claim(server, recipients[2], state["rows"]["RP-003"]["balance_id"]),
        )
    )
    returned_hash = claim_mod.take_back(server, payer, state["rows"]["RP-003"]["balance_id"])
    claim_mod.mark_returned(state, "RP-003", returned_hash)
    print(f"  returned RP-003 — {tx_link(returned_hash)}")
    store.save(state, state_path)

    print("\n[5] reconcile from public ledger data")
    chain = rc.collect(server, state)
    findings = rc.classify(state, chain)
    for finding in findings:
        print(f"  {finding.ref:<8} {finding.status:<10} {finding.amount:>12}  {finding.settle_tx or '-'}")
    print(f"  {rc.summary(findings)}")

    dashboard = render.write(ROOT / "web" / "dashboard.html", render.render(state, findings))
    print(f"  wrote {dashboard}")

    evidence = {
        "network": "testnet",
        "horizon": server.horizon_url,
        "explorer": explorer_base(),
        "generated_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "payer": payer.public_key,
        "roster_digest": state["roster_digest"],
        "rows": [
            {
                "ref": ref,
                "account": row.get("account"),
                "amount": row.get("amount"),
                "claim_by_kst": row.get("claim_by"),
                "balance_id": row.get("balance_id"),
                "create_tx": row.get("create_tx"),
                "claim_tx": row.get("claim_tx"),
                "return_tx": row.get("return_tx"),
                "final_status": next(f.status for f in findings if f.ref == ref),
            }
            for ref, row in state["rows"].items()
        ],
        "refusals": refusals,
        "summary": rc.summary(findings),
    }
    evidence_path = ROOT / "evidence" / "onchain.json"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {evidence_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
