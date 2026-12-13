"""A one-page report the office can open, and an auditor can check.

No server, no build step: the HTML is written next to the state file and can be
mailed to a supervisor as-is. Every row links to the ledger, so the page never
asks to be believed.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from decimal import Decimal

from . import reconcile as rc
from .net import balance_link, tx_link

CSS = """
:root{--ink:#17202a;--muted:#5d6d7e;--line:#dfe6ec;--bg:#f6f8fa;
--open:#1d6fb8;--open-bg:#e8f2fb;--expired:#a8560a;--expired-bg:#fdf0e2;
--collected:#12715b;--collected-bg:#e4f6f0;--returned:#6b3fa0;--returned-bg:#f0eafa;
--unsettled:#8a6d00;--unsettled-bg:#fbf5d9;--missing:#6b7a86;--missing-bg:#eef1f4}
*{box-sizing:border-box}
body{margin:0;padding:32px 20px 64px;background:var(--bg);color:var(--ink);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Apple SD Gothic Neo","Malgun Gothic",sans-serif}
.wrap{max-width:1040px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}
.sub{color:var(--muted);font-size:13px;margin-bottom:24px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin-bottom:24px}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .n{font-size:24px;font-weight:700;font-variant-numeric:tabular-nums}
.card .l{font-size:12px;color:var(--muted)}
.card .n.open{color:var(--open)}.card .n.expired{color:var(--expired)}
.card .n.collected{color:var(--collected)}.card .n.returned{color:var(--returned)}
.card .n.unsettled{color:var(--unsettled)}.card .n.missing{color:var(--missing)}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top;font-size:13.5px}
th{background:#fbfcfd;font-size:12px;color:var(--muted);font-weight:600;letter-spacing:.02em}
tr:last-child td{border-bottom:0}
td.amt{text-align:right;font-variant-numeric:tabular-nums}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}
.pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:600;white-space:nowrap}
.pill.open{color:var(--open);background:var(--open-bg)}
.pill.expired{color:var(--expired);background:var(--expired-bg)}
.pill.collected{color:var(--collected);background:var(--collected-bg)}
.pill.returned{color:var(--returned);background:var(--returned-bg)}
.pill.unsettled{color:var(--unsettled);background:var(--unsettled-bg)}
.pill.missing{color:var(--missing);background:var(--missing-bg)}
a{color:#1b5e9c}
.note{font-size:12px;color:var(--muted);margin-top:6px}
.foot{margin-top:22px;font-size:12.5px;color:var(--muted)}
.foot code{background:#fff;border:1px solid var(--line);border-radius:4px;padding:1px 5px}
"""


def _mask(account: str) -> str:
    return f"{account[:6]}…{account[-4:]}" if len(account) > 12 else account


def _link(href: str | None, text: str) -> str:
    if not href:
        return '<span class="note">—</span>'
    return f'<a class="mono" href="{html.escape(href)}">{html.escape(text)}</a>'


def render(state: dict, findings: list[rc.Finding], generated_at: datetime | None = None) -> str:
    generated_at = generated_at or datetime.now(tz=timezone.utc)
    counts = rc.summary(findings)
    total_amount = sum((Decimal(f.amount) for f in findings if f.amount), Decimal(0))
    settled = sum(
        (Decimal(f.amount) for f in findings if f.amount and f.status in (rc.COLLECTED, rc.RETURNED)),
        Decimal(0),
    )
    cards = "".join(
        f'<div class="card"><div class="n {status}">{counts.get(status, 0)}</div>'
        f'<div class="l">{rc.LEGEND[status]}</div></div>'
        for status in (rc.OPEN, rc.EXPIRED, rc.COLLECTED, rc.RETURNED, rc.UNSETTLED, rc.MISSING)
    )
    rows = []
    for f in findings:
        settle_label = {rc.COLLECTED: "수령", rc.RETURNED: "반환"}.get(f.status, "정산")
        rows.append(
            "<tr>"
            f'<td class="mono">{html.escape(f.ref)}</td>'
            f"<td>{html.escape(f.label)}<div class=\"note mono\">{html.escape(_mask(f.account))}</div></td>"
            f'<td class="amt">{Decimal(f.amount):,.2f}</td>'
            f"<td class=\"mono\">{html.escape((f.claim_by or '')[:16].replace('T', ' '))}</td>"
            f'<td><span class="pill {f.status}">{rc.LEGEND.get(f.status, f.status)}</span>'
            + ("".join(f'<div class="note">{html.escape(n)}</div>' for n in f.notes))
            + "</td>"
            f'<td>{_link(tx_link(f.create_tx), "지급")}</td>'
            f'<td>{_link(tx_link(f.settle_tx), settle_label)}</td>'
            f'<td>{_link(balance_link(f.balance_id), "잔액")}</td>'
            "</tr>"
        )
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Return Post — 지급·반환 대장</title><style>{CSS}</style></head>
<body><div class="wrap">
<h1>Return Post — 지급·반환 대장</h1>
<div class="sub">{html.escape(state.get('network', 'testnet'))} · 지급 계정
<span class="mono">{html.escape(_mask(state.get('payer', '')))}</span> ·
{generated_at.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC 기준 · 명단 합계 {total_amount:,.2f} · 확정 {settled:,.2f}</div>
<div class="cards">{cards}</div>
<table><thead><tr>
<th>접수번호</th><th>대상</th><th>금액</th><th>수령 기한</th><th>상태</th><th>지급</th><th>정산</th><th>잔액</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table>
<div class="foot">
<p><strong>어떻게 확인하나</strong> — 각 링크는 스텔라 테스트넷 탐색기로 열립니다. 지급 트랜잭션에 그 사람의
잔액이 만들어졌고, 그 잔액의 수령 조건은 <code>기한 전 = 본인</code>, <code>기한 후 = 지급기관</code> 두 개뿐입니다.
기한이 지나면 지급기관이 회수하는 트랜잭션이 새로 생기고, 그 전에는 어떤 계정으로도 찾을 수 없습니다.</p>
<p><strong>왜 반환이 자동인가</strong> — 회수는 별도 프로그램이 아니라 원장의 조건입니다. 서버가 꺼져 있어도
기한이 지나면 본인은 못 찾고 지급기관만 찾을 수 있습니다.</p>
<p>이 파일은 <code>state/state.json</code>과 공개 원장 조회만으로 만들어졌습니다. 명단 원본과 지갑 비밀키는 여기에 없습니다.</p>
</div></div></body></html>
"""


def write(path, html_text: str) -> str:
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_text, encoding="utf-8")
    return str(path)
