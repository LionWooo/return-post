# DoraHacks submission — paste-ready

**Hackathon:** Stellar Hacks: Full Orbit (submission period 2026-12-14 → 2026-12-29, DoraHacks clock)
**Track:** no required theme; native XLM payments, claimable balances, agent-adjacent tooling
**Repo:** `return-post` (local commit, to be pushed to a public GitHub repo — see "남은 일")
**Live evidence:** `evidence/onchain.json` + the transaction links in the README
**Demo video:** optional under the rules; a 2-minute script is in `docs/DEMO.md`

---

## Title

Return Post — disbursements that come back on their own

## Tagline (one line)

Public money that nobody collects returns to the office on the ledger's own
schedule — no cron job, no admin key, no chasing phone calls.

## Description

Every payout office has a second, unglamorous job after the money leaves: finding
out who never collected it, and getting it back before the books close. Return
Post makes that second job part of the payout.

Each roster row becomes one Stellar claimable balance with exactly two
claimants:

* the recipient, who may claim **before** `ABS(claim_by)`
* the payer, who may claim only **NOT before** `ABS(claim_by)`

The two predicates are complements, so there is no moment when the money belongs
to nobody and no moment when it belongs to two people. Because the deadline is a
ledger condition rather than a rule in our software, the return happens whether
or not our process is running, and a claim from anyone else fails with
`op_cannot_claim` — not because we rejected it, but because no predicate names
them.

Around that core there are the four moves an office makes: check the sheet
(duplicate references, past deadlines, sub-stroop amounts), pay out (one
transaction per person, so each person has one receipt), reconcile from public
ledger data, and print a one-page report where every row links to the chain.

**What is actually working** (testnet, 2026-12-14, all links in the README):

* 4 people paid out in 4 transactions, 135.64 XLM total
* 2 people collected (`f508a3d8…`, `4e40b77b…`)
* 1 deadline passed; the recipient's claim was refused (`op_cannot_claim`) and the
  payer took the 62.4 XLM back (`789d0acd…`)
* 1 balance is still claimable, with its predicate visible on the ledger
* rerunning the same roster sent nothing — idempotency by reference
* a stranger's claim was refused (`op_cannot_claim`)
* 20 unit tests, no network needed

**Why it belongs on Stellar.** The return leg is the part of aid and refund
delivery that stablecoin rails have not solved: a transfer that lands in an
unused account is not a solved payment. Claimable balances with a complementary
predicate pair turn "unclaimed" into a scheduled, auditable state instead of an
accounting problem — and the proof is public, so a supervisor can check it
without trusting the operator.

## Built with

Python 3.12 · stellar-sdk 11 · Stellar testnet (Horizon) · native XLM claimable
balances with `ABS(before)` / `NOT` predicates · no database, no server required

## What we learned

* A predicate pair is a cleaner "escrow with expiry" than a smart contract for
  this job: no contract to audit, no upgrade path, and the condition is legible
  in the explorer.
* One transaction per person costs almost nothing on Stellar and buys the office
  the thing it needs most after the fact: a per-person receipt.
* The hard part of the product is not the payment, it is reconciliation — which
  is why most of the code is about reading public state rather than moving money.

## Next steps (stated as not done)

* Sponsored wallet creation plus a claim page, so a recipient with no account can
  collect (sponsored reserves + a one-time claim link)
* An issued stablecoin asset so the sheet amount equals received amount
* Replace last-200-operations claim discovery with a ledger indexer for
  programmes of tens of thousands of rows

---

## 남은 일 (재현님 단계 — 대행하지 않았습니다)

1. **GitHub 공개 저장소 만들기·푸시** — `github (@LionWooo)`가 `needs_reauth` 상태라
   원격 푸시를 하지 않았습니다. 재인증 후:

   ```bash
   cd work/contest/hackathon-10/return-post
   gh repo create return-post --public --source=. --push
   ```

2. **DoraHacks 등록·제출** — 2026-12-14 01:00(KST)부터 제출이 열립니다. 로그인 후
   "Submit Build"에서 위 설명을 붙이고 저장소 URL을 넣습니다.
3. **(선택) 2분 영상** — 규정상 선택 사항입니다. `docs/DEMO.md` 대본대로 녹음하면
   됩니다(본인 목소리 권장).
4. 수상 시 Didit 신원확인(정부 발급 신분증 + 셀피)과 XLM 수령 주소 필요.
