# Return Post

**Disbursements that come back on their own.**

Public money leaves an office, reaches some people, and never reaches others.
Today the office chases the second group by phone, reissues by hand, and writes
the loss off at year end. Return Post moves the return leg into the payout
itself: every recipient's money sits in a Stellar claimable balance that only
they can claim before a deadline, and that only the payer can take back after it.
The deadline is enforced by the ledger, so the return needs no cron job, no admin
key, and no one remembering to check.

Submitted to **Stellar Hacks: Full Orbit** (submission period 2026-12-14 →
2026-12-29).

## What it does

One row of the office's own spreadsheet becomes one claimable balance with two
claimants:

| who | may claim | meaning |
| --- | --- | --- |
| the recipient | `before ABS(claim_by)` | their money, until the deadline |
| the payer | `NOT before ABS(claim_by)` | the same money, only after the deadline |

The predicates are exact complements, so there is no window where both parties
can claim and none where neither can. Nobody else holds a predicate at all, which
is why a stranger's claim is refused by the ledger rather than by our code.

Around that, the four things an office actually does:

```
roster-check   validate the sheet before anything moves
disburse       one transaction per person → one receipt per person
reconcile      ask the public ledger who collected, who did not, what came back
dashboard      a one-page report a supervisor can read and an auditor can verify
```

## Who it is for

Municipal and non-profit payout desks: winter fuel payments, emergency living
costs, fee refunds, small grants to named beneficiaries. The people on the list
are the ones least likely to chase a payment — and the ones an office most needs
to close the books on. Every row carries the reference the office already uses
(a case number), so the tool fits an existing ledger instead of replacing it.

## How to run it

Python 3.11+ and network access to Stellar testnet.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 1. a roster: ref,label,account,amount,claim_by,note  (see data/roster_example.csv)
python -m returnpost.cli roster-check data/roster_example.csv

# 2. a payer account on testnet and its secret in the environment
export RETURNPOST_PAYER_SECRET=S...     # fund the public key with friendbot first

# 3. pay out (safe to rerun: rows already sent are skipped)
python -m returnpost.cli disburse data/roster_example.csv
python -m returnpost.cli reconcile --json evidence/reconcile.json
python -m returnpost.cli dashboard
```

One command reproduces the whole story, including a deadline that passes while
you watch, on the live testnet:

```bash
python -m scripts.live_demo      # ~3 minutes, writes evidence/onchain.json
```

Tests (no network):

```bash
python -m unittest discover -s tests -v      # 20 tests
```

## Evidence from a live run (testnet, 2026-12-14)

Full machine-readable record: [`evidence/onchain.json`](evidence/onchain.json).

| ref | amount (XLM) | status | transaction |
| --- | --- | --- | --- |
| RP-001 | 45.25 | collected | claim [`f508a3d8…`](https://stellar.expert/explorer/testnet/tx/f508a3d8b1ad5f1b493aa0144b33f40ad68a749371f0c2b52fdc8bf0f8c5a5f5) |
| RP-002 | 18.00 | collected | claim [`4e40b77b…`](https://stellar.expert/explorer/testnet/tx/4e40b77b396623416d9f7d838d49581cb0e240355db08aee9a77bc427139d850) |
| RP-003 | 62.40 | returned after deadline | return [`789d0acd…`](https://stellar.expert/explorer/testnet/tx/789d0acd361d0781a8c76218bda624de552b4862d31f4b9c9dab436f5ea862c5) |
| RP-004 | 9.99 | still claimable | balance [`c944bcfb…`](https://stellar.expert/explorer/testnet/claimable_balance/00000000c944bcfb460df90c87944149946045c0943b5d63b8d17bd2929c732cdce7d0a9) |

Two claims the ledger refused, kept as evidence that the conditions are the
ledger's and not ours:

* a stranger trying to claim RP-001 → `tx_failed: op_cannot_claim`
* the recipient of RP-003 trying to claim one second after the deadline → `tx_failed: op_cannot_claim`

Rerunning the same roster sent nothing: `skip 4 row(s) already sent — reruns never pay twice`.

## Design notes

* **One transaction per person, not one batch.** A batch is cheaper by fractions
  of a cent and takes away the only thing the office needs later: a single
  transaction hash to point at when one person calls.
* **The office's file is not the source of truth.** `state/state.json` maps a
  reference to a balance id so a rerun cannot pay twice; whether the money was
  collected is always read back from the public ledger.
* **Reconciliation uses public data only.** The payer's and each recipient's
  account histories are public on Stellar, so a third party can reproduce the
  report without any key of ours.
* **Strict roster checks.** Duplicate references, past deadlines, invalid
  accounts, sub-stroop amounts and empty labels are all reported together, before
  a single transaction is built.

## Known limits (stated plainly)

* **Recipients need a Stellar account today.** Creating a wallet for someone who
  has none (sponsored reserves + a claim page) is the next step, not a claim of
  this version. The demo therefore funds recipients from friendbot.
* **Asset is native XLM on testnet.** A production deployment would use a
  stablecoin issued on Stellar so the amount on the sheet is the amount received;
  the code paths are asset-agnostic but not yet exercised with an issued asset.
* **The claim operation is discovered from account history**, limited to the last
  200 operations per account per run. A ledger indexer (or Soroban events) would
  remove that bound for very large programmes.
* **No partial claims, no instalments.** One balance = one amount = one decision.
* The payer secret is read from an environment variable and never stored; the
  demo's `state/wallets.json` is git-ignored and testnet-only.

## Layout

```
returnpost/    roster checks · conditions · disbursement · claim/return · reconcile · report
tests/         20 unit tests, no network
scripts/       live_demo.py — the end-to-end run on testnet
data/          roster_example.csv (synthetic rows, testnet keys only)
docs/          SUBMISSION.md · RULES-MAP.md · DEMO.md
evidence/      onchain.json — the run quoted above
web/           dashboard.html — generated report
```

MIT licensed.
