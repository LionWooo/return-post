"""Return Post — disbursements that come back on their own.

Public money leaves an office, reaches some people, and never reaches others.
Return Post makes the return leg part of the payout: each recipient's money sits
in a Stellar claimable balance that only they can claim before a deadline, and
that only the payer can take back after it. No cron job, no admin key, no manual
chase — the ledger enforces the schedule.
"""

__version__ = "1.0.0"
