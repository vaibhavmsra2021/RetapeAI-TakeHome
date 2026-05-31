"""Ledger simulation and program-fee allocation."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from feasibility.models import Client


def _ledger_events(
    client: Client,
    draft_increment: int = 0,
    lump_date: date | None = None,
    lump_amount: int = 0,
) -> dict[date, dict[str, int]]:
    events: dict[date, dict[str, int]] = defaultdict(
        lambda: {"credits": 0, "debits": 0}
    )
    for entry in client.ledger:
        if entry.date <= client.as_of_date:
            continue
        if entry.type == "credit":
            amt = entry.amount_cents + draft_increment
            events[entry.date]["credits"] += amt
        else:
            events[entry.date]["debits"] += entry.amount_cents
    if lump_date is not None and lump_amount > 0:
        events[lump_date]["credits"] += lump_amount
    return events


def balance_before_date(
    client: Client,
    target: date,
    events: dict[date, dict[str, int]],
    scheduled_debits: dict[date, int],
) -> int | None:
    """Balance after credits and debits on all dates strictly before target."""
    balance = client.current_balance_cents
    horizon = client.last_draft_date
    dates = sorted(d for d in set(events) | set(scheduled_debits) if d <= horizon)
    for d in dates:
        if d >= target:
            break
        balance += events[d]["credits"]
        balance -= events[d]["debits"]
        balance -= scheduled_debits.get(d, 0)
        if balance < 0:
            return None
    return balance


def allocate_program_fee(
    client: Client,
    cadence_dates: list[date],
    creditor_by_date: dict[date, int],
    program_fee_total: int,
    bank_fee_cents: int,
    events: dict[date, dict[str, int]],
) -> dict[date, tuple[int, int, int]] | None:
    """Front-load program fee across cadence dates up to horizon.

    Returns {date: (creditor, program_fee, bank_fee)} or None if infeasible.
    """
    horizon = client.last_draft_date
    scheduled_debits: dict[date, int] = {}
    result: dict[date, tuple[int, int, int]] = {}
    remaining_fee = program_fee_total

    for d in cadence_dates:
        if d > horizon:
            break
        creditor = creditor_by_date.get(d, 0)
        bank = bank_fee_cents if creditor > 0 else 0

        bal = balance_before_date(client, d, events, scheduled_debits)
        if bal is None:
            return None
        bal += events[d]["credits"]

        committed = events[d]["debits"] + scheduled_debits.get(d, 0)
        outflow = creditor + bank
        available = bal - committed - outflow
        if available < 0:
            return None

        fee = min(remaining_fee, available)
        remaining_fee -= fee
        scheduled_debits[d] = scheduled_debits.get(d, 0) + outflow + fee
        if creditor > 0 or fee > 0:
            result[d] = (creditor, fee, bank)

    if remaining_fee > 0:
        return None
    return result


def simulate_schedule(
    client: Client,
    schedule_by_date: dict[date, tuple[int, int, int]],
    events: dict[date, dict[str, int]],
) -> tuple[bool, dict[date, int]]:
    """Run full simulation; return (ok, ending_balance_by_date for schedule rows)."""
    balance = client.current_balance_cents
    horizon = client.last_draft_date
    all_dates = sorted(set(events) | set(schedule_by_date))
    row_balances: dict[date, int] = {}

    for d in all_dates:
        if d > horizon:
            break
        balance += events[d]["credits"]
        if d in schedule_by_date:
            creditor, fee, bank = schedule_by_date[d]
            debit = creditor + fee + bank
        else:
            debit = 0
        balance -= events[d]["debits"]
        balance -= debit
        if balance < 0:
            return False, {}
        if d in schedule_by_date:
            row_balances[d] = balance

    return True, row_balances


