"""Money helpers — round-half-up and offer/fee totals."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from feasibility.models import Client, CreditorRules, Offer


def round_half_up(value: float) -> int:
    """Round to nearest integer; ties (.5) round away from zero."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def offer_total_cents(offer: Offer) -> int:
    return round_half_up(offer.settlement_pct * offer.current_balance_cents)


def program_fee_total_cents(offer: Offer, rules: CreditorRules) -> int:
    return round_half_up(rules.program_fee_pct * offer.original_balance_cents)


def count_future_drafts(client: Client) -> int:
    """Draft credits in the ledger dated after as_of_date."""
    return sum(
        1
        for e in client.ledger
        if e.type == "credit" and e.date > client.as_of_date
    )
