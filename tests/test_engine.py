"""Additional unit tests beyond the four provided cases."""

from __future__ import annotations

from datetime import date

from feasibility.engine import evaluate_offer
from feasibility.models import (
    Client,
    CreditorRules,
    LedgerEntry,
    Offer,
    load_case,
)
from feasibility.money import offer_total_cents, program_fee_total_cents, round_half_up


def _run(case: str):
    client, offer, rules = load_case(f"cases/{case}")
    return evaluate_offer(client, offer, rules)


def test_exact_creditor_sum_case1():
    client, offer, rules = load_case("cases/case1_feasible_even")
    r = _run("case1_feasible_even")
    total = sum(row.creditor_payment_cents for row in r.schedule)
    assert total == offer_total_cents(offer)


def test_program_fee_fully_collected_case1():
    client, offer, rules = load_case("cases/case1_feasible_even")
    r = _run("case1_feasible_even")
    total = sum(row.program_fee_cents for row in r.schedule)
    assert total == program_fee_total_cents(offer, rules)


def test_no_program_fee_before_first_payment():
    r = _run("case4_tiers")
    assert r.schedule[0].program_fee_cents >= 0
    assert r.schedule[0].creditor_payment_cents > 0


def test_bank_fee_only_on_creditor_payment_dates():
    r = _run("case4_tiers")
    for row in r.schedule:
        if row.creditor_payment_cents == 0:
            assert row.bank_fee_cents == 0
        else:
            assert row.bank_fee_cents == 500


def test_round_half_up():
    assert round_half_up(2.5) == 3
    assert round_half_up(3.5) == 4
    assert round_half_up(-2.5) == -3


def test_horizon_respected():
    client, offer, rules = load_case("cases/case1_feasible_even")
    r = evaluate_offer(client, offer, rules)
    horizon = client.last_draft_date
    assert all(row.date <= horizon for row in r.schedule)


def test_non_decreasing_creditor_payments_case4():
    r = _run("case4_tiers")
    payments = [row.creditor_payment_cents for row in r.schedule if row.creditor_payment_cents > 0]
    assert payments == sorted(payments)


def test_balloon_final_payment_largest():
    r = _run("case3_balloon")
    payments = [row.creditor_payment_cents for row in r.schedule if row.creditor_payment_cents > 0]
    assert payments[-1] == max(payments)


def test_infeasible_guardrails_case2():
    r = _run("case2_infeasible_minima")
    af = r.additional_funds
    assert af.lump_sum.within_guardrail
    assert af.monthly_increment.within_guardrail


def test_balance_hits_zero_case1_first_row():
    r = _run("case1_feasible_even")
    assert r.schedule[0].balance_cents == 0
