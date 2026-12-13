# Judging criteria → what to open

Stellar Hacks: Full Orbit scores four things out of 100. This is the shortest
path from each question to the file or link that answers it.

| Criterion | Points | Where it is answered | Proof |
| --- | --- | --- | --- |
| **Working product** — does it build, run and do what the README says? | 30 | `README.md` → "How to run it"; `AGENTS.md` → three-minute path | 20 unit tests pass offline; `python -m scripts.live_demo` re-runs the whole flow on testnet in ~3 min; 4 create txs, 2 claim txs, 1 return tx, 1 still-open balance, all in `evidence/onchain.json` |
| **Innovation** — new for Stellar, or a real twist on a known idea | 25 | `returnpost/plan.py` | The deadline is a *complementary predicate pair*: recipient `before ABS`, payer `NOT before ABS`. The return is enforced by the ledger, needs no cron/admin key, and a third party's claim fails on-chain (`op_cannot_claim`, kept as evidence) |
| **Market fit** — who is it for, would they use it | 25 | `README.md` → "Who it is for"; `web/dashboard.html` | Municipal and non-profit payout desks (winter fuel, emergency living costs, refunds). The output is a one-page reconciliation a supervisor signs and an auditor re-derives from public data |
| **Code quality** — would another developer trust it | 20 | `returnpost/` module split, tests, `AGENTS.md` | Pure functions for the two decisions that matter (`plan.for_row`, `reconcile.classify`); IO isolated in `net.py` and `reconcile.collect`; no secrets in the repo; limits written down instead of hidden |

## Rule requirements → where they are met

| Rule (Official Rules §4, Details page) | Status |
| --- | --- |
| Public source repository with full source and a README (what / who / how to run) | `README.md` in this repo. **Push to GitHub is a remaining step** (see `docs/SUBMISSION.md` — GitHub needs re-authorisation) |
| Something that runs on Stellar testnet or mainnet, with contract IDs or transaction hashes | Native claimable balances; 4 create txs + 2 claim txs + 1 return tx, listed in `README.md` and `evidence/onchain.json` |
| Clear run instructions (setup, env vars, one command) | `AGENTS.md`; `docs/SUBMISSION.md`; env var is only `RETURNPOST_PAYER_SECRET` |
| Optional demo video | Not produced; 2-minute script in `docs/DEMO.md` |
| Only work done during the submission period is scored | All code and the live run were produced on 2026-12-14, the first day of the submission window |
| No secrets, no private keys in the repository | `state/` and wallet files are git-ignored; payer key comes from an environment variable |

## Two refusals worth pointing at

Both were produced by the ledger, not by our code, and both are recorded in
`evidence/onchain.json` under `refusals`:

1. A stranger (a funded account with no predicate) claims RP-001 → `tx_failed: op_cannot_claim`
2. The recipient of RP-003 claims one second after its deadline → `tx_failed: op_cannot_claim`

The second one is the whole idea: the deadline is not advisory.
