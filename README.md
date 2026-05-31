# Settlement Feasibility & Fee Engine — Take-home

Welcome, and thanks for taking the time. The full problem is in
[`ASSIGNMENT.md`](./ASSIGNMENT.md). This README is just orientation.

## The task in one line

Given a client's escrow account, a settlement offer, and a creditor's rules,
decide whether the offer is affordable (and schedule it, collecting our fee as
early as allowed) or — if not — compute the minimum extra funding needed.

## Setup

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

## Layout

```
hiring_takehome/
├── ASSIGNMENT.md
├── feasibility/
│   ├── models.py            # data models, JSON loaders, date helpers (provided)
│   ├── engine.py            # public entry: evaluate_offer()
│   ├── result.py            # Result / ScheduleRow dataclasses
│   ├── money.py             # round-half-up, offer/fee totals
│   ├── payments.py          # floor rules and payment shape builders
│   ├── simulation.py        # ledger simulation and fee allocation
│   └── solver.py            # search over k, min-funds solvers
├── cases/
├── tests/
├── run.py
└── requirements.txt
```

## Approach

The solver has three layers:

1. **Shape builder** (`payments.py`) — given a payment count `k` and creditor
   flags, construct a non-decreasing creditor payment list that sums exactly to
   the offer total and respects floors, token pays, tiers, and `max_segments`.
2. **Fee allocator** (`simulation.py`) — greedily front-loads the program fee
   across cadence dates (including fee-only tail dates) while simulating the
   ledger date-by-date with credits-before-debits ordering.
3. **Search** (`solver.py`) — tries every valid `k`, picks the schedule with
   lexicographically maximum early fee collection; when nothing works, binary
   searches minimum lump sum (over draft/cadence dates) and minimum uniform draft
   increment.

### Payment shape interpretation

| Flag | Shape | How built |
|------|-------|-----------|
| `even_pays` | `"even"` | Split offer total across `k` payments; remainder cents go to the latest payments. |
| `is_ballooning_allowed` | `"balloon"` | All but the last payment sit at the position floor; the final payment absorbs the remainder. |
| Neither | `"staircase"` | Partition `k` into ≤ `max_segments` groups; each group gets a uniform level at least its floor minimum; leftover cents raise the last group's level. |

For balloon + tiers: early payments use position floors (including tier step-ups
where applicable); the balloon is the final payment and must still be ≥
the previous payment and its own floor.

### Assumptions

- **Round-half-up** is implemented explicitly via `Decimal` (not Python's
  built-in `round`).
- When multiple `k` values produce the same fee front-loading, any one is
  acceptable (tests do not pin a unique schedule).
- Lump-sum placement is searched over draft dates, cadence dates, and
  `first_draft_date` — earlier dates are weakly better so the minimum `L`
  found on any of these is sufficient.
- JSON field `current_balance_cents` on the offer is the creditor balance
  (per the provided loaders, not `creditor_balance_cents` from the assignment
  draft).

### Known limitations

- Staircase search enumerates segment compositions (works well for small
  `max_segments` and `k`; would need a different approach at very large counts).
- No optimization beyond brute-force `k` and composition search — adequate for
  the case sizes here.

## Run

```bash
# evaluate a single case (prints the Result as JSON)
python run.py cases/case1_feasible_even

# tests
pytest -q
```

Out of the box, `tests/test_smoke.py` passes. After implementation,
`tests/test_cases.py` and `tests/test_engine.py` should also pass.

## What to submit

Your implementation, your tests, and a short README section describing:
- your approach and the alternatives you considered,
- **your interpretation of the payment shapes** (even / staircase / balloon — we
  left these loosely defined on purpose),
- assumptions you made, and known edge cases / limitations.

Budget ~5–6 hours. Prefer a correct, well-tested core over breadth. When in
doubt, write down your assumption and keep going.
