"""Core solver: find feasible schedules and minimum additional funding."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from feasibility.result import (
    AdditionalFunds,
    FundsOption,
    Result,
    ScheduleRow,
)
from feasibility.models import (
    Client,
    CreditorRules,
    Offer,
    default_first_payment_date,
    monthly_payment_dates,
)
from feasibility.money import (
    count_future_drafts,
    offer_total_cents,
    program_fee_total_cents,
    round_half_up,
)
from feasibility.payments import build_creditor_payments
from feasibility.simulation import (
    _ledger_events,
    allocate_program_fee,
    simulate_schedule,
)


@dataclass
class _Candidate:
    pay_shape: str
    fee_tuple: tuple[int, ...]
    schedule_by_date: dict[date, tuple[int, int, int]]
    row_balances: dict[date, int]


def _cadence_dates(client: Client, offer: Offer) -> list[date]:
    start = offer.first_payment_date or default_first_payment_date(client)
    horizon = client.last_draft_date
    dates: list[date] = []
    i = 0
    while True:
        d = monthly_payment_dates(start, i + 1)[-1]
        if d > horizon:
            break
        dates.append(d)
        i += 1
    return dates


def _max_creditor_payments(cadence: list[date], rules: CreditorRules) -> int:
    return min(len(cadence), rules.max_payments, rules.max_terms)


def _try_schedule(
    client: Client,
    offer: Offer,
    rules: CreditorRules,
    k: int,
    cadence: list[date],
    offer_total: int,
    program_fee: int,
    draft_increment: int = 0,
    lump_date: date | None = None,
    lump_amount: int = 0,
) -> _Candidate | None:
    payment_dates = cadence[:k]
    payments, shape = build_creditor_payments(offer_total, k, rules)
    if payments is None or sum(payments) != offer_total:
        return None

    creditor_by_date = dict(zip(payment_dates, payments))
    events = _ledger_events(client, draft_increment, lump_date, lump_amount)
    schedule = allocate_program_fee(
        client,
        cadence,
        creditor_by_date,
        program_fee,
        rules.bank_fee_cents,
        events,
    )
    if schedule is None:
        return None

    ok, row_balances = simulate_schedule(client, schedule, events)
    if not ok:
        return None

    fee_tuple = tuple(schedule[d][1] for d in cadence if d in schedule)
    return _Candidate(shape, fee_tuple, schedule, row_balances)


def _best_candidate(
    client: Client,
    offer: Offer,
    rules: CreditorRules,
    draft_increment: int = 0,
    lump_date: date | None = None,
    lump_amount: int = 0,
) -> _Candidate | None:
    cadence = _cadence_dates(client, offer)
    if not cadence:
        return None
    offer_total = offer_total_cents(offer)
    program_fee = program_fee_total_cents(offer, rules)
    max_k = _max_creditor_payments(cadence, rules)

    best: _Candidate | None = None
    for k in range(1, max_k + 1):
        cand = _try_schedule(
            client,
            offer,
            rules,
            k,
            cadence,
            offer_total,
            program_fee,
            draft_increment,
            lump_date,
            lump_amount,
        )
        if cand is None:
            continue
        if best is None or cand.fee_tuple > best.fee_tuple:
            best = cand
    return best


def _candidate_to_result(cand: _Candidate) -> Result:
    rows = [
        ScheduleRow(
            date=d,
            creditor_payment_cents=cred,
            program_fee_cents=prog,
            bank_fee_cents=bank,
            balance_cents=cand.row_balances[d],
        )
        for d, (cred, prog, bank) in sorted(cand.schedule_by_date.items())
    ]
    return Result(
        feasible=True,
        pay_shape_used=cand.pay_shape,
        schedule=rows,
        additional_funds=None,
    )


def _candidate_dates(client: Client, cadence: list[date]) -> list[date]:
    """Dates on which a lump sum may be placed (on or before horizon)."""
    horizon = client.last_draft_date
    dates = {
        e.date
        for e in client.ledger
        if e.date > client.as_of_date and e.date <= horizon
    }
    dates.update(d for d in cadence if d <= horizon)
    dates.add(client.first_draft_date)
    return sorted(dates)


def _min_lump_sum(
    client: Client,
    offer: Offer,
    rules: CreditorRules,
    offer_total: int,
) -> FundsOption:
    guardrail_limit = round_half_up(0.65 * offer_total)
    best_amount: int | None = None
    best_date: date | None = None

    for d in _candidate_dates(client, _cadence_dates(client, offer)):
        lo, hi = 0, offer_total + program_fee_total_cents(offer, rules) + 500_000
        if _best_candidate(client, offer, rules, lump_date=d, lump_amount=hi) is None:
            continue
        while lo < hi:
            mid = (lo + hi) // 2
            if _best_candidate(client, offer, rules, lump_date=d, lump_amount=mid):
                hi = mid
            else:
                lo = mid + 1
        if _best_candidate(client, offer, rules, lump_date=d, lump_amount=lo):
            if best_amount is None or lo < best_amount:
                best_amount = lo
                best_date = d

    if best_amount is None:
        return FundsOption(
            amount_cents=0,
            within_guardrail=True,
            reason="no feasible schedule even with extra funding",
            date=client.first_draft_date,
        )

    within = best_amount <= guardrail_limit
    reason = "" if within else f"exceeds guardrail of {guardrail_limit} cents"
    return FundsOption(
        amount_cents=best_amount,
        within_guardrail=within,
        reason=reason,
        date=best_date,
    )


def _min_monthly_increment(
    client: Client,
    offer: Offer,
    rules: CreditorRules,
) -> FundsOption:
    num_drafts = count_future_drafts(client)
    guardrail_limit = max(10000, round_half_up(0.40 * client.draft_amount_cents))

    lo, hi = 0, 500_000
    if _best_candidate(client, offer, rules, draft_increment=hi) is None:
        return FundsOption(
            amount_cents=0,
            within_guardrail=True,
            reason="no feasible schedule even with extra funding",
            num_drafts=num_drafts,
        )

    while lo < hi:
        mid = (lo + hi) // 2
        if _best_candidate(client, offer, rules, draft_increment=mid):
            hi = mid
        else:
            lo = mid + 1

    within = lo <= guardrail_limit
    reason = "" if within else f"exceeds guardrail of {guardrail_limit} cents"
    return FundsOption(
        amount_cents=lo,
        within_guardrail=within,
        reason=reason,
        num_drafts=num_drafts,
    )


def solve(client: Client, offer: Offer, rules: CreditorRules) -> Result:
    cand = _best_candidate(client, offer, rules)
    if cand is not None:
        return _candidate_to_result(cand)

    offer_total = offer_total_cents(offer)
    return Result(
        feasible=False,
        pay_shape_used=None,
        schedule=None,
        additional_funds=AdditionalFunds(
            lump_sum=_min_lump_sum(client, offer, rules, offer_total),
            monthly_increment=_min_monthly_increment(client, offer, rules),
        ),
    )
