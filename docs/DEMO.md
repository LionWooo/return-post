# 2분 데모 대본 (선택 사항)

규정상 영상은 선택입니다. 만들 경우 본인 목소리로, 영어 자막을 붙이는 편이
심사에 유리합니다. 화면은 `web/dashboard.html`과 `evidence/onchain.json` 링크만
써도 충분합니다. 녹음이 어려우면 제출문의 트랜잭션 링크로 대체됩니다.

| 시간 | 화면 | 말할 것 |
| --- | --- | --- |
| 0:00–0:15 | `data/roster_demo.csv` 4줄 | "An office pays four people. One of them will never come and collect." |
| 0:15–0:40 | `disburse` 실행 로그 | "Four rows, four transactions — one receipt per person. Each balance has two claimants: the person until the deadline, the office after it." |
| 0:40–0:55 | 탐색기 잔액의 claimants | "Before the deadline only she can claim. After it, only the office can. Nobody else holds a predicate." |
| 0:55–1:15 | `claim` 두 건 로그 | "Two people collect. The ledger records it; nothing else has to run." |
| 1:15–1:40 | 거절 로그 두 줄 | "A stranger tries: `op_cannot_claim`. The person whose deadline passed tries one second late: `op_cannot_claim`. That refusal is the product." |
| 1:40–1:55 | `take-back` 실행 + 반환 트랜잭션 | "The office takes back what nobody collected. No cron job, no admin key — the condition was always on the ledger." |
| 1:55–2:10 | `dashboard.html` 요약 카드 | "One page: open, expired, collected, returned. Every row links to the chain, so a supervisor checks it without trusting us." |
| 2:10–2:20 | 마무리 | "Return Post. The return leg of public money, on the ledger." |

## 녹음 전 확인

- 화면 해상도 1920×1080, 브라우저 확대 100%
- 터미널 폰트 16pt 이상 (심사위원이 링크를 읽을 수 있게)
- 영상 길이 2분 20초 이내, MP4, 공개 업로드
