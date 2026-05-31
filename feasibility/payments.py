"""Payment floor computation and creditor payment shape builders."""

from __future__ import annotations

from feasibility.models import CreditorRules


def payment_floor(rules: CreditorRules, position: int) -> int:
    """Minimum allowed creditor payment at 1-based position."""
    floor = rules.min_payment_cents
    for from_pos, min_c in rules.min_payment_tiers:
        if position >= from_pos:
            floor = max(floor, min_c)
    if position > rules.max_token_pays:
        floor = max(floor, rules.min_payment_cents + 1)
    return floor


def payment_floors(rules: CreditorRules, k: int) -> list[int]:
    return [payment_floor(rules, i + 1) for i in range(k)]


def even_creditor_payments(offer_total: int, k: int) -> list[int]:
    base = offer_total // k
    rem = offer_total % k
    return [base + (1 if i >= k - rem else 0) for i in range(k)]


def balloon_creditor_payments(
    offer_total: int, k: int, rules: CreditorRules
) -> list[int] | None:
    floors = payment_floors(rules, k)
    if k == 1:
        if offer_total < floors[0]:
            return None
        return [offer_total]
    early = floors[: k - 1]
    last = offer_total - sum(early)
    if last < floors[-1] or last < early[-1]:
        return None
    return early + [last]


def _compositions(n: int, max_parts: int) -> list[list[int]]:
    """Positive part sizes summing to n, at most max_parts groups."""
    out: list[list[int]] = []

    def rec(remaining: int, parts_left: int, current: list[int]) -> None:
        if parts_left == 1:
            if remaining > 0:
                out.append(current + [remaining])
            return
        for size in range(1, remaining - (parts_left - 2) + 1):
            rec(remaining - size, parts_left - 1, current + [size])

    for parts in range(1, max_parts + 1):
        rec(n, parts, [])
    return out


def staircase_creditor_payments(
    offer_total: int, k: int, rules: CreditorRules
) -> list[int] | None:
    """Build a non-decreasing staircase with at most max_segments distinct levels."""
    floors = payment_floors(rules, k)
    max_seg = rules.max_segments

    for comp in _compositions(k, max_seg):
        idx = 0
        seg_floors: list[int] = []
        for seg_len in comp:
            seg_floors.append(max(floors[idx : idx + seg_len]))
            idx += seg_len

        levels = seg_floors[:]
        min_sum = sum(n * lv for n, lv in zip(comp, levels))
        if min_sum > offer_total:
            continue
        extra = offer_total - min_sum
        if extra == 0:
            payments = _expand_levels(comp, levels)
            if _valid_payments(payments, floors, max_seg):
                return payments
            continue

        # Raise the last segment level to absorb remaining cents.
        last_n = comp[-1]
        if extra % last_n != 0:
            continue
        levels[-1] += extra // last_n
        if len(levels) > 1 and levels[-1] < levels[-2]:
            continue
        payments = _expand_levels(comp, levels)
        if _valid_payments(payments, floors, max_seg):
            return payments

    return None


def _expand_levels(comp: list[int], levels: list[int]) -> list[int]:
    out: list[int] = []
    for n, lv in zip(comp, levels):
        out.extend([lv] * n)
    return out


def _valid_payments(
    payments: list[int], floors: list[int], max_segments: int
) -> bool:
    if len(payments) != len(floors):
        return False
    if any(p < f for p, f in zip(payments, floors)):
        return False
    if any(payments[i] < payments[i - 1] for i in range(1, len(payments))):
        return False
    if len(set(payments)) > max_segments:
        return False
    return True


def build_creditor_payments(
    offer_total: int, k: int, rules: CreditorRules
) -> tuple[list[int] | None, str]:
    if rules.even_pays:
        payments = even_creditor_payments(offer_total, k)
        floors = payment_floors(rules, k)
        if not _valid_payments(payments, floors, 1):
            return None, "even"
        return payments, "even"
    if rules.is_ballooning_allowed:
        payments = balloon_creditor_payments(offer_total, k, rules)
        return payments, "balloon"
    payments = staircase_creditor_payments(offer_total, k, rules)
    return payments, "staircase"
