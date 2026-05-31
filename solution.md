# Solution Write-up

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

### Alternatives considered

- **LP / constraint solver (e.g. OR-Tools)** — would handle feasibility and
  min-funds exactly but adds a dependency and is heavier than needed for the
  small `k` and segment counts here. Chose explicit enumeration for clarity and
  zero extra deps.
- **Fixed payment shape templates** — hard-coding "always balloon" or "always
  two-step staircase" would fail the assignment's intent; shapes are derived from
  creditor flags plus the front-load-fee objective.
- **Analytical min-funds formula** — cash-flow timing depends on draft vs.
  cadence alignment, so binary search over lump sum and draft increment reuses
  the same feasibility check rather than a closed-form estimate.

## Payment shape interpretation

| Flag | Shape | How built |
|------|-------|-----------|
| `even_pays` | `"even"` | Split offer total across `k` payments; remainder cents go to the latest payments. |
| `is_ballooning_allowed` | `"balloon"` | All but the last payment sit at the position floor; the final payment absorbs the remainder. |
| Neither | `"staircase"` | Partition `k` into ≤ `max_segments` groups; each group gets a uniform level at least its floor minimum; leftover cents raise the last group's level. |

For balloon + tiers: early payments use position floors (including tier step-ups
where applicable); the balloon is the final payment and must still be ≥
the previous payment and its own floor.

## Assumptions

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

## Known limitations

- Staircase search enumerates segment compositions (works well for small
  `max_segments` and `k`; would need a different approach at very large counts).
- No optimization beyond brute-force `k` and composition search — adequate for
  the case sizes here.
