"""Reading and checking the payout roster.

A roster is the office's own spreadsheet: one row per person, with a reference
the office already uses (a case number, a voucher number), the amount, and the
day after which the money should come back.

The checker is deliberately strict and returns every problem it finds, so an
office fixes the sheet once instead of discovering rows failing one at a time
after the first transfer.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from stellar_sdk import StrKey

KST = timezone(timedelta(hours=9))
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,23}$")
MAX_AMOUNT = Decimal("1000000")
MAX_CLAIM_WINDOW_DAYS = 365

COLUMNS = ("ref", "label", "account", "amount", "claim_by", "note")


@dataclass(frozen=True)
class Row:
    """One person's payout. `claim_by` is the last moment they can claim."""

    ref: str
    label: str
    account: str
    amount: Decimal
    claim_by: datetime
    note: str = ""

    def claim_by_unix(self) -> int:
        return int(self.claim_by.timestamp())


def parse_claim_by(text: str | None) -> datetime | None:
    """Accept `2026-12-29`, `2026-12-29 18:00` and ISO datetimes.

    A bare date means the end of that day in Korea time: a deadline written as a
    day should not quietly end at midnight at its start.
    """
    if not text:
        return None
    raw = text.strip().replace(".", "-").replace("/", "-")
    naive: datetime | None = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            naive = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    if naive is None:
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
        naive = parsed.replace(tzinfo=None) if parsed.tzinfo else parsed
    if len(raw) == 10:  # bare date → end of day, KST
        naive = naive.replace(hour=23, minute=59, second=59)
    return naive.replace(tzinfo=KST)


def load(path: str | Path) -> list[Row]:
    """Read a roster CSV. Raises ValueError with every problem found."""
    path = Path(path)
    rows: list[Row] = []
    problems: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in ("ref", "label", "account", "amount", "claim_by") if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"roster is missing column(s): {', '.join(missing)}")
        for index, raw in enumerate(reader, start=2):
            ref = (raw.get("ref") or "").strip()
            label = (raw.get("label") or "").strip()
            account = (raw.get("account") or "").strip()
            amount_text = (raw.get("amount") or "").strip()
            claim_by_text = (raw.get("claim_by") or "").strip()
            try:
                amount = Decimal(amount_text)
            except InvalidOperation:
                amount = Decimal(0)
                problems.append(f"line {index}: amount is not a number ({amount_text!r})")
            claim_by = parse_claim_by(claim_by_text)
            if claim_by is None:
                problems.append(f"line {index}: claim_by is not a date ({claim_by_text!r})")
                claim_by = datetime(1970, 1, 1, tzinfo=KST)
            rows.append(
                Row(
                    ref=ref,
                    label=label,
                    account=account,
                    amount=amount,
                    claim_by=claim_by,
                    note=(raw.get("note") or "").strip(),
                )
            )
    problems.extend(check(rows))
    if problems:
        raise ValueError("roster problems:\n  " + "\n  ".join(problems))
    return rows


def check(rows: list[Row], now: datetime | None = None) -> list[str]:
    """Every reason this roster must not be paid out, as readable lines."""
    now = now or datetime.now(tz=KST)
    problems: list[str] = []
    seen: dict[str, int] = {}
    for row in rows:
        where = f"row {row.ref or '(no ref)'}"
        if not REF_RE.match(row.ref or ""):
            problems.append(f"{where}: ref must be 1-24 chars of letters, digits, - or _")
        elif row.ref in seen:
            problems.append(f"{where}: duplicate ref (also on row {seen[row.ref]})")
        else:
            seen[row.ref] = len(seen) + 1
        if not row.label:
            problems.append(f"{where}: label is empty — the office cannot tell who this is")
        if not StrKey.is_valid_ed25519_public_key(row.account):
            problems.append(f"{where}: account is not a Stellar public key")
        if row.amount <= 0:
            problems.append(f"{where}: amount must be greater than zero")
        elif row.amount > MAX_AMOUNT:
            problems.append(f"{where}: amount above {MAX_AMOUNT} — split the payout")
        elif -row.amount.as_tuple().exponent > 7:
            problems.append(f"{where}: amount has more than 7 decimals")
        window = row.claim_by - now
        if window <= timedelta(0):
            problems.append(f"{where}: claim_by {row.claim_by:%Y-%m-%d %H:%M} has already passed")
        elif window > timedelta(days=MAX_CLAIM_WINDOW_DAYS):
            problems.append(f"{where}: claim_by is more than {MAX_CLAIM_WINDOW_DAYS} days away")
    if not rows:
        problems.append("roster has no rows")
    return problems


def total(rows: list[Row]) -> Decimal:
    return sum((r.amount for r in rows), Decimal(0))
