# AGENTS.md — run Return Post in three minutes

This repository is a submission for Stellar Hacks: Full Orbit. Judges are
expected to clone it and run it; nothing here needs an account, a key, or a paid
service except a Stellar **testnet** account you can create for free.

## 1. Install

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

## 2. Reproduce the on-chain evidence without touching the network

```bash
python -m unittest discover -s tests -v
```

20 tests, no network, ~0.01s. They cover the deadline arithmetic, the two-claimant
condition, the roster checks, idempotency, and the reconciliation states.

## 3. Reproduce it on testnet (about 3 minutes)

```bash
python -m scripts.live_demo
```

The script creates a payer and four recipients, funds them from friendbot, pays
out `data/roster_demo.csv` (written by the script itself), has two people collect,
waits out one short deadline, shows two claims being refused
(`op_cannot_claim`), takes that money back, and writes:

* `evidence/onchain.json` — every transaction hash, balance id and refusal
* `web/dashboard.html` — the one-page report

## 4. Use it as an office would

```bash
export RETURNPOST_PAYER_SECRET=S...           # a funded testnet account
python -m returnpost.cli roster-check data/roster_example.csv
python -m returnpost.cli disburse data/roster_example.csv
python -m returnpost.cli reconcile --json evidence/reconcile.json
python -m returnpost.cli dashboard
```

`disburse` is idempotent: rerun it with the same roster and it reports
`skip N row(s) already sent` instead of paying twice.

## Where to look first

| question | file |
| --- | --- |
| How is the deadline enforced? | `returnpost/plan.py` (two complementary predicates) |
| Why is a rerun safe? | `returnpost/store.py` + `returnpost/disburse.py` |
| How is "collected" decided? | `returnpost/reconcile.py` (`classify`, `collect`) |
| What does the office see? | `returnpost/render.py` |
| What was actually run? | `evidence/onchain.json` |

## Honest limits

Recipients must already have a Stellar account (sponsored wallet creation is the
next step). The asset is native XLM on testnet; production would use a Stellar
stablecoin. Claim discovery reads the last 200 operations per account.
