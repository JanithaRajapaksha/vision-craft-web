# Vision Craft Shared Accounts: Splitwise-style Implementation Plan

**For:** Antigravity (coding agent)
**Input:** `ACCOUNTING_ALGORITHMS.md` (current behaviour) and the code in `back-end/app/modules/`
**This document replaces:** sections 3, 4, 5.2–5.3 and 6 of the current algorithm document

---

## 0. Agent instructions (read first)

1. Read this whole file, then the code in `accounting/`, `founders/` and `commercial/`.
2. Do Phase 0 and write your implementation plan. **Wait for human approval before changing code.**
3. Work one phase at a time. A phase is done only when its tests pass. Report and stop after each.
4. This plan was written from the algorithm document, **not from the source code**. Where the code differs, report it before continuing.
5. Money is integer cents inside the engine and `Numeric(15,2)` in the database. Never use `float`.
6. Never edit or delete a posted journal entry. Correct with reversal or adjusting entries.
7. Never run a migration or backfill against production without a backup and human sign-off.
8. Ask when a decision in section 3 is unclear. Do not guess who paid or received money.

---

## 1. Target model

There is no business bank account, so **every rupee of business money is paid or held by a founder**. Only three things change balances:

| Event | Meaning | Balance effect (positive = founder is owed) |
|---|---|---|
| `EXPENSE` | Founder P paid a business cost | P `+total`; each participant `-share` |
| `INCOME` | Founder R collected business money | R `-total`; each participant `+share` |
| `TRANSFER` | Founder X paid founder Y | X `+amount`; Y `-amount` |

Rules that must always hold:

- The entries of every event sum to **exactly 0**.
- A founder's balance is the sum of their entries. Balances sum to **exactly 0**.
- Shares are stored when the event is posted. A later change in founders never re-splits history.
- Posted events are immutable. To undo one, post its negation.

With equal splits this gives the same result as your `net_invested - fair_share` formula, once the inputs are correct. It also supports unequal and partial splits.

---

## 2. Problems to fix

"Doc" means the behaviour is described in the current document. "Verify" means it depends on code that the document does not show.

| ID | Severity | Problem | Basis | Fix |
|---|---|---|---|---|
| C1 | Critical | **Reimbursement never charges whoever paid it.** A pays 4,000, B collects 4,000, A is reimbursed from B's cash. Everyone should be at 0, but the formula gives A +1,000, B -3,000, C +1,000, D +1,000. | Doc | Repayment is a `TRANSFER` with a named sender. Retire the reimburse action. |
| C2 | Critical | **Direct company expenses never reach founder balances.** A pays 4,000 through quick expense and nobody owes A anything. | Doc | Require `paid_by_founder_id`; post an `EXPENSE` event. |
| C3 | Critical | **Reset to `UNPAID` zeroes the order but keeps receipts.** Income and held cash stay, and paying again counts twice. The invoice can stay `PAID`. | Doc; verify receipts are not deleted | Void each receipt with a reversal. Derive order and invoice status from live receipts. |
| C4 | Critical | **Unknown collector name falls back to the first founder**, so cash is charged to the wrong person. | Doc | Require `collected_by_founder_id`; reject with 422. |
| C5 | Critical | **Contributions and withdrawals have no counterparty.** A collects 4,000, then records withdrawing that same cash: A goes from -3,000 to -6,000. | Doc | Stop using them as balance events. Money between founders is a `TRANSFER`. |
| C6 | Critical | **Possible double count or cancellation:** account balance is added to the table sum. If both are written, contributions double. If drawings is classed `EQUITY`, its balance goes negative and can cancel withdrawals. | Verify | One source of truth: shared events. |
| H1 | High | Expense approval workflow replaced: submitted expenses now post immediately to `shared_events` in one transaction and count in balances right away. | Updated | Post `EXPENSE` immediately on submit; remove Approve/Reject; keep Void with required reason and show who added and who voided each expense. |
| H2 | High | `PAID` with a smaller `paid_amount_lkr` marks the order fully paid. Overpayment is not capped. | Doc | Status is derived from receipts; reject amounts above the remainder. |
| H3 | High | Concurrent or retried requests can create duplicate receipts. | Verify | Row lock plus unique idempotency key. |
| H4 | High | No journal entries are described for payments or settlements, so the ledger cannot match founder balances. | Verify | Post one journal entry per event (section 6). |
| H5 | High | Only equal splits across the current founder list. | Doc | Store per-event shares. |
| M1 | Medium | Rounded `fair_share` can leave balances not summing to zero (pool 100.01 leaves 0.01). | Doc | Integer cents; distribute the remainder. |
| M2 | Medium | `weekly` covers 8 days (`today - 7` to `today`). | Doc | Use `today - 6`. |
| M3 | Medium | Reversing a claim or expense journal entry can leave the claim active, or remove the expense from a past period. | Verify | Block generic reversal of event-linked entries; void through the event. |
| M4 | Medium | Reports count inventory-asset claims as expenses but drop direct expenses posted to asset accounts. | Doc | Report both from `EXPENSE` events. |

**Keep:** the greedy debt simplification. It is not guaranteed to be minimal for large groups, but it is minimal for 4 members (test P02).

---

## 3. Decisions (defaults to use unless the owner changes them)

| # | Default |
|---|---|
| D1 | **Updated:** Submitted expenses post immediately to `shared_events` in one transaction and count in balances straight away (replaces pending-claim workflow). |
| D2 | **Updated:** Expense approval is removed (no Approve or Reject endpoints/buttons). Any founder can void a posted expense with a required reason, and the UI shows who added and who voided each expense. |
| D3 | Contribution and withdrawal forms are removed. History is classified by hand (section 9). |
| D4 | Only the recipient confirms a settlement. Paying more than owed is allowed after a UI warning, because the ledger must record real cash. |
| D5 | Leftover cents rotate between participants using the event sequence number. |
| D6 | Cash basis: income counts when money is collected, cost when it is paid (inventory included). |
| D7 | Default participants are founders active on the event date. Customer income is split by ownership (25% each today). |
| D8 | Direct expense posts immediately without approval, as it does now. |

---

## 4. Data model

Existing tables stay as **workflow records** (claims, receipts, settlements). Two new tables hold the **posted truth**.

**`shared_events`**

| Column | Notes |
|---|---|
| `id` | primary key |
| `seq` | unique, from a database sequence |
| `kind` | `EXPENSE`, `INCOME`, `TRANSFER` |
| `amount` | `Numeric(15,2)`, `> 0` |
| `actor_founder_id` | payer, collector or sender |
| `counterparty_founder_id` | recipient; only for `TRANSFER` |
| `split_method` | `EQUAL`, `EXACT`, `PERCENT`, `SHARES`; null for transfers |
| `occurred_on` | business date in `Asia/Colombo` |
| `source_type`, `source_id` | the claim, receipt, settlement or direct expense |
| `reversal_of_id` | set on a reversing event |
| `journal_entry_id` | not null |
| `created_by`, `created_at` | audit |

Constraints: unique `(source_type, source_id)` where `reversal_of_id` is null; unique `reversal_of_id`; a reversing event cannot be reversed.

**`shared_event_entries`**: `event_id`, `founder_id`, `share_amount` (the participant's share, zero if not participating), `net_amount` (signed balance effect). Unique `(event_id, founder_id)`. `SUM(net_amount) = 0` per event, enforced in the posting service and tested.

**Other changes:** `founders.active_from`; `founder_id` required on direct expense; unique `idempotency_key` on payment receipts; `voided_at`, `voided_by`, `void_reason` on receipts; split method and inputs on expense claims.

---

## 5. Algorithms

Create `founders/split_engine.py` exactly as below. It is pure: no database, no framework.

```python
"""Pure split engine. Money is int cents. Positive balance = founder is owed."""
from decimal import Decimal


def to_cents(amount: Decimal) -> int:
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("more than 2 decimal places")
    return int(cents)


def _check_total(total: int) -> None:
    if type(total) is not int or total <= 0:
        raise ValueError("total must be a positive int (cents)")


def split_equal(total: int, members: list[str], offset: int = 0) -> dict[str, int]:
    _check_total(total)
    if not members or len(set(members)) != len(members):
        raise ValueError("members must be non-empty and unique")
    base, remainder = divmod(total, len(members))
    shares = {m: base for m in members}
    for i in range(remainder):
        shares[members[(offset + i) % len(members)]] += 1
    return shares


def split_weighted(total: int, weights: dict[str, int]) -> dict[str, int]:
    """Largest-remainder split. Weights are ints (share units or basis points)."""
    _check_total(total)
    if any(type(w) is not int or w < 0 for w in weights.values()):
        raise ValueError("weights must be non-negative ints")
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        raise ValueError("weights must not all be zero")
    shares = {m: total * w // weight_sum for m, w in weights.items()}
    left = total - sum(shares.values())
    # sorted() is stable, so ties follow the order of `weights`
    order = sorted(weights, key=lambda m: -(total * weights[m] % weight_sum))
    for m in order[:left]:
        shares[m] += 1
    return shares


def split_percent(total: int, basis_points: dict[str, int]) -> dict[str, int]:
    if sum(basis_points.values()) != 10_000:
        raise ValueError("percentages must total 100.00")
    return split_weighted(total, basis_points)


def split_exact(total: int, amounts: dict[str, int]) -> dict[str, int]:
    _check_total(total)
    if any(type(a) is not int or a < 0 for a in amounts.values()):
        raise ValueError("amounts must be non-negative ints")
    if sum(amounts.values()) != total:
        raise ValueError("exact amounts must equal the total")
    return dict(amounts)


def expense_entries(payer: str, shares: dict[str, int]) -> dict[str, int]:
    entries = {m: -s for m, s in shares.items()}
    entries[payer] = entries.get(payer, 0) + sum(shares.values())
    return entries


def income_entries(receiver: str, shares: dict[str, int]) -> dict[str, int]:
    return reverse_entries(expense_entries(receiver, shares))


def transfer_entries(sender: str, recipient: str, amount: int) -> dict[str, int]:
    _check_total(amount)
    if sender == recipient:
        raise ValueError("sender and recipient must differ")
    return {sender: amount, recipient: -amount}


def reverse_entries(entries: dict[str, int]) -> dict[str, int]:
    return {m: -v for m, v in entries.items()}


def balances(events: list[dict[str, int]], members: list[str]) -> dict[str, int]:
    result = {m: 0 for m in members}
    for entries in events:
        if sum(entries.values()) != 0:
            raise ValueError("event entries must sum to zero")
        for m, v in entries.items():
            result[m] += v  # KeyError on an unknown member is intentional
    return result


def simplify(balance: dict[str, int]) -> list[tuple[str, str, int]]:
    """Greedy largest-debtor to largest-creditor. At most n-1 transfers."""
    if sum(balance.values()) != 0:
        raise ValueError("balances must sum to zero")
    order = {m: i for i, m in enumerate(balance)}
    key = lambda item: (-item[1], order[item[0]])
    debtors = [list(x) for x in sorted(((m, -v) for m, v in balance.items() if v < 0), key=key)]
    creditors = [list(x) for x in sorted(((m, v) for m, v in balance.items() if v > 0), key=key)]
    transfers, d, c = [], 0, 0
    while d < len(debtors) and c < len(creditors):
        amount = min(debtors[d][1], creditors[c][1])
        transfers.append((debtors[d][0], creditors[c][0], amount))
        debtors[d][1] -= amount
        creditors[c][1] -= amount
        if debtors[d][1] == 0:
            d += 1
        if creditors[c][1] == 0:
            c += 1
    return transfers
```

**Posting service** (`post_shared_event`), all in **one database transaction**:

1. Lock the source row (`SELECT ... FOR UPDATE`).
2. If an event already exists for this source, return it.
3. Validate founders, amount, date and split.
4. Compute shares and entries with the engine; pass `seq` as the equal-split offset.
5. Post the journal entry (section 6), locking affected accounts in ID order.
6. Insert the event and its entries.
7. Commit once. Any failure rolls back everything, so no helper may commit on its own.

**Balances:** `SELECT founder_id, SUM(net_amount) ... GROUP BY founder_id`, including zero rows for founders without entries. Do not cache at first.

---

## 6. Ledger posting

Reuse each founder's `payable_account_id` (`2051`–`2054`) as a **founder current account**. A positive balance means the business owes the founder; a negative balance means the founder holds business money.

| Event | Debit | Credit |
|---|---|---|
| Expense paid by P | Expense or inventory account | Current(P) |
| Income collected by R | Current(R) | Sales revenue |
| Transfer X to Y | Current(Y) | Current(X) |
| Void | Swap the original lines | |

Reconciliation invariant, for every founder:

`balance = Current(f) + f's share of income - f's share of expenses`

Add an admin-only check that reports any difference. It must be 0.00.

---

## 7. Lifecycle and API

| Action | Endpoint | Behaviour |
|---|---|---|
| Submit expense | `POST /founders/expenses` | Saves expense (`POSTED`) and posts `EXPENSE` immediately in one transaction; returns `added_by` and `voided_by`. |
| Approve / Reject | **Removed** | Endpoints removed (404); no approval step. |
| Void expense | `POST /founders/expenses/{id}/void` | `POSTED` (or legacy `APPROVED`) only; posts reversal; reason required; records `voided_by`. |
| Reimburse | `.../reimburse` | Return `410 Gone`. UI shows "Settle up". |
| Direct expense | `POST /accounting/expenses/quick` | Requires payer; posts `EXPENSE`. |
| Record payment | `POST /commercial/orders/{id}/record-payment` | Body: `amount`, `collected_by_founder_id`, `payment_method`, `received_on`, `idempotency_key`. Posts `INCOME`. |
| Void payment | `POST /commercial/payments/{receipt_id}/void` | Posts reversal; recalculates order and invoice. |
| Old `PATCH .../payment` | remove after the frontend moves | It must not have separate money logic meanwhile. |
| Settlement | create, then confirm or reject | `TRANSFER` posted only on confirm. |
| Overview | `GET` founder overview | See below. |

Order state is always derived: paid = sum of non-voided receipts; `UNPAID` at 0, `PAID` at total, otherwise `PARTIALLY_PAID`. The same idempotency key with the same body returns the first receipt; with a different body it returns 409.

**Overview, per founder:** `expenses_paid`, `expense_share`, `income_collected`, `income_share`, `transfers_sent`, `transfers_received`, `net_balance`, `status` (`TO_RECEIVE` if > 0, `TO_PAY` if < 0, `SETTLED` if 0), `pending_claims_total` (legacy `SUBMITTED` rows only; `0.00` for new expenses), plus `simplified_settlement_transfers`.

`net_balance = expenses_paid - expense_share - income_collected + income_share + transfers_sent - transfers_received`

Suggested transfers are advice only. Nothing changes until a settlement is confirmed.

---

## 8. Income and expense report

- Income = `INCOME` events minus their reversals, grouped by payment method.
- Expenses = `EXPENSE` events minus their reversals, grouped by account.
- `TRANSFER` events are excluded. Net = income - expenses.
- Filter on `occurred_on`, inclusive. A reversal is dated the day it is made, so past periods do not change.
- `daily` = today; `weekly` = today-6 to today; `monthly` = 1st to today; `custom` must have start <= end.

---

## 9. Migrating existing data

Write an idempotent script with a `--dry-run` default.

| Existing data | Becomes | Ledger adjustment |
|---|---|---|
| Approved claim | `EXPENSE` | none, link the existing `JE-FEXP` |
| Legacy submitted claim (pre-change only) | stays pending | none |
| Reimbursed claim | `EXPENSE` + `TRANSFER` from the real payer to the claimant | Debit old payment account, credit Current(real payer) |
| `DIRECT-EXPENSE` entry | `EXPENSE` | Debit old payment account, credit Current(real payer) |
| Customer receipt | `INCOME` | Debit Current(collector), credit revenue |
| Confirmed settlement | `TRANSFER` | Debit Current(to), credit Current(from) |
| Contributions, withdrawals, capital and drawings balances | manual: transfer, expense, or ignore | per classification |

Also:

- Skip entries already reversed.
- Before posting, export for **human review**: every reimbursement and direct expense (who really paid?), receipts on orders now `UNPAID`, possible duplicate receipts, and receipts whose founder does not match the order's `payment_collected_by`.
- Check whether payments or settlements already post journal entries. If so, link them rather than post twice.
- Produce a per-founder report of old balance, new balance and the items explaining the difference. **All founders approve it before cutover.** Differences are expected where bugs existed.

---

## 10. Phases

| Phase | Work | Done when |
|---|---|---|
| 0 | Read code, answer every "Verify" item, list callers of changed endpoints, add tests that capture current behaviour | Findings and plan approved |
| 1 | `split_engine.py` and unit tests | Section 11.1 passes |
| 2 | Migrations and posting service | Migration up and down works; atomicity tests pass |
| 3 | Connect write paths and matching frontend forms; write events while screens still read old data | API tests pass |
| 4 | New overview and report behind a feature flag | Report and reconciliation tests pass |
| 5 | Backfill on a copy of production | Run twice with no duplicates; reconciliation 0.00; founders sign off |
| 6 | Backup, pause writes, backfill production, switch flag | Smoke test passes; rollback = flag off |

---

## 11. Test cases

### 11.1 Engine tests (runnable)

Save as `test_split_engine.py` and adjust the import path. Scenario values are in cents via `rs()`.

```python
import itertools
import random
from decimal import Decimal

import pytest

from split_engine import *

M = ["A", "B", "C", "D"]


def rs(x):  # whole rupees -> cents
    return x * 100


def expense(payer, amount, members=M):
    return expense_entries(payer, split_equal(amount, members))


def income(receiver, amount, members=M):
    return income_entries(receiver, split_equal(amount, members))


# --- splitting ---
def test_U01_equal_exact_division():
    assert split_equal(400000, M) == dict.fromkeys(M, 100000)

def test_U02_equal_remainder():
    assert split_equal(10001, M) == {"A": 2501, "B": 2500, "C": 2500, "D": 2500}

def test_U03_remainder_rotates():
    assert split_equal(10002, M, offset=3) == {"A": 2501, "B": 2500, "C": 2500, "D": 2501}

def test_U04_one_cent():
    assert split_equal(1, M) == {"A": 1, "B": 0, "C": 0, "D": 0}

def test_U05_percent():
    assert split_percent(100000, {"A": 4000, "B": 3000, "C": 2000, "D": 1000}) == {
        "A": 40000, "B": 30000, "C": 20000, "D": 10000}

def test_U06_shares_largest_remainder():
    assert split_weighted(100, {"A": 1, "B": 1, "C": 1}) == {"A": 34, "B": 33, "C": 33}

def test_U07_zero_weight_gets_nothing():
    assert split_weighted(101, {"A": 0, "B": 1, "C": 1}) == {"A": 0, "B": 51, "C": 50}

@pytest.mark.parametrize("call", [
    lambda: split_equal(0, M),
    lambda: split_equal(-1, M),
    lambda: split_equal(10.5, M),
    lambda: split_equal(100, []),
    lambda: split_equal(100, ["A", "A"]),
    lambda: split_percent(100, {"A": 5000, "B": 4999}),
    lambda: split_exact(100, {"A": 50, "B": 49}),
    lambda: split_exact(100, {"A": 150, "B": -50}),
    lambda: split_weighted(100, {"A": 0, "B": 0}),
    lambda: transfer_entries("A", "A", 100),
    lambda: transfer_entries("A", "B", 0),
    lambda: to_cents(Decimal("1.005")),
])
def test_U08_invalid_input_rejected(call):
    with pytest.raises(ValueError):
        call()


# --- balances ---
def test_B01_one_expense():
    assert balances([expense("A", rs(4000))], M) == {
        "A": rs(3000), "B": rs(-1000), "C": rs(-1000), "D": rs(-1000)}

def test_B02_scenario_step_by_step():
    events = [expense("A", rs(4000))]
    events.append(income("B", rs(10000)))
    assert balances(events, M) == {"A": rs(5500), "B": rs(-8500), "C": rs(1500), "D": rs(1500)}
    events.append(transfer_entries("B", "A", rs(5500)))
    assert balances(events, M) == {"A": 0, "B": rs(-3000), "C": rs(1500), "D": rs(1500)}
    plan = simplify(balances(events, M))
    assert plan == [("B", "C", rs(1500)), ("B", "D", rs(1500))]
    events += [transfer_entries(*t) for t in plan]
    assert balances(events, M) == dict.fromkeys(M, 0)

def test_B03_repay_expense_via_transfers():
    """Regression for the old reimbursement bug: everyone must end at zero."""
    events = [expense("A", rs(4000)), income("B", rs(4000)),
              transfer_entries("B", "A", rs(4000))]
    assert balances(events, M) == dict.fromkeys(M, 0)

def test_B04_expense_paid_from_held_cash():
    events = [income("A", rs(4000)), expense("A", rs(4000))]
    assert balances(events, M) == dict.fromkeys(M, 0)

def test_B05_reversal_restores_balances():
    e = expense("C", 12345)
    assert balances([e, reverse_entries(e)], M) == dict.fromkeys(M, 0)

def test_B06_subset_participants():
    b = balances([expense("A", rs(900), ["A", "B", "C"])], M)
    assert b == {"A": rs(600), "B": rs(-300), "C": rs(-300), "D": 0}

def test_B07_payer_not_a_participant():
    b = balances([expense("D", rs(900), ["A", "B", "C"])], M)
    assert b == {"A": rs(-300), "B": rs(-300), "C": rs(-300), "D": rs(900)}

def test_B08_late_joiner_keeps_history():
    old = expense("A", rs(4000))
    b = balances([old], M + ["E"])
    assert b["E"] == 0 and b["A"] == rs(3000)

def test_B09_unbalanced_event_rejected():
    with pytest.raises(ValueError):
        balances([{"A": 1}], M)


# --- simplification ---
def test_S01_all_settled():
    assert simplify(dict.fromkeys(M, 0)) == []

def test_S02_two_exact_pairs():
    assert simplify({"A": 700, "B": 300, "C": -300, "D": -700}) == [
        ("D", "A", 700), ("C", "B", 300)]

def test_S03_one_debtor():
    assert simplify({"A": 3, "B": 2, "C": 1, "D": -6}) == [
        ("D", "A", 3), ("D", "B", 2), ("D", "C", 1)]

def test_S04_one_cent_is_not_settled():
    assert simplify({"A": 1, "B": -1}) == [("B", "A", 1)]

def test_S05_unbalanced_rejected():
    with pytest.raises(ValueError):
        simplify({"A": 1, "B": 0})


# --- randomized invariants ---
def test_P01_random_histories():
    rng = random.Random(42)
    for _ in range(2000):
        events = []
        for i in range(rng.randint(1, 30)):
            kind = rng.choice(["expense", "income", "transfer"])
            amount = rng.randint(1, 10_000_000)
            if kind == "transfer":
                events.append(transfer_entries(*rng.sample(M, 2), amount))
            else:
                part = rng.sample(M, rng.randint(1, 4))
                shares = split_equal(amount, part, offset=i)
                assert sum(shares.values()) == amount
                assert max(shares.values()) - min(shares.values()) <= 1
                fn = expense_entries if kind == "expense" else income_entries
                events.append(fn(rng.choice(M), shares))
        b = balances(events, M)
        assert sum(b.values()) == 0
        plan = simplify(b)
        assert len(plan) <= len(M) - 1
        assert all(a > 0 for _, _, a in plan)
        after = balances(events + [transfer_entries(*t) for t in plan], M)
        assert after == dict.fromkeys(M, 0)

def test_P02_greedy_is_minimal_for_four():
    """Minimum transfers = members with a balance - zero-sum groups."""
    def best(values):
        values = [v for v in values if v]
        def groups(rest):
            if not rest:
                return 0
            first, others = rest[0], rest[1:]
            found = -99
            for k in range(len(others) + 1):
                for combo in itertools.combinations(range(len(others)), k):
                    if first + sum(others[i] for i in combo) == 0:
                        left = [v for i, v in enumerate(others) if i not in combo]
                        found = max(found, 1 + groups(left))
            return found
        return len(values) - groups(values)
    r = range(-6, 7)
    for a, b, c in itertools.product(r, r, r):
        bal = dict(zip(M, [a, b, c, -(a + b + c)]))
        assert len(simplify(bal)) == best(list(bal.values()))
```

Worked scenario used by `B02` (LKR):

| Step | A | B | C | D |
|---|---|---|---|---|
| A pays 4,000 expense | +3,000 | -1,000 | -1,000 | -1,000 |
| B collects 10,000 | +5,500 | -8,500 | +1,500 | +1,500 |
| B pays A 5,500 | 0 | -3,000 | +1,500 | +1,500 |
| B pays C 1,500 and D 1,500 | 0 | 0 | 0 | 0 |

### 11.2 API and database tests

Run against the same database engine as production. Starting point: 4 founders, all balances 0.

| ID | When | Then |
|---|---|---|
| API-01 | A submits a 4,000 claim | Balances 0; pending total 4,000; no event |
| API-02 | B approves it | A +3,000, others -1,000; one balanced journal entry |
| API-03 | A approves own claim | 403; nothing changes |
| API-04 | Approve the same claim twice, at once | One event, one journal entry |
| API-05 | Reject a claim | No balance or report effect |
| API-06 | Void an approved claim | Balances return to 0; original rows unchanged |
| API-07 | Void it again | 409 |
| API-08 | Call reimburse | 410 |
| API-09 | Direct expense without payer | 422 |
| API-10 | Direct expense 4,000 paid by A | A +3,000 |
| API-11 | Order total 1,000; record 400 | `PARTIALLY_PAID`; one receipt of 400 |
| API-12 | Then record 600 | `PAID`; invoice `PAID` |
| API-13 | Then record 1 | 400; no receipt |
| API-14 | Order total 1,000; record 1,001 | 422; nothing saved |
| API-15 | Record 0, -5 or 10.005 | 422 |
| API-16 | Unknown or missing collector | 422; nobody is charged |
| API-17 | Repeat a request with the same key | Same receipt; one event |
| API-18 | Same key, different amount | 409 |
| API-19 | Two concurrent 600 payments on a 1,000 order | One succeeds, one is rejected |
| API-20 | Void a payment | Order and invoice status drop; balances restored |
| API-21 | Void, then pay again | Income counted once |
| API-22 | Create a settlement, not confirmed | Balances unchanged |
| API-23 | Sender or third founder confirms | 403 |
| API-24 | Recipient confirms twice | One `TRANSFER` |
| API-25 | Settlement to self | 422 |
| API-26 | Force the journal step to fail | No event, entry, balance or status change |
| API-27 | Generic reversal of an event-linked journal entry | 409 |
| API-28 | Add a fifth founder, then read balances | Old events unchanged; new founder at 0 |
| API-29 | Unauthenticated or non-founder calls a write endpoint | 401 or 403 |

### 11.3 Report, reconciliation and migration tests

| ID | Check |
|---|---|
| REP-01 | Weekly includes `today-6` and excludes `today-7` |
| REP-02 | A payment at 00:30 Colombo time falls on that Colombo date |
| REP-03 | Transfers appear in neither income nor expenses |
| REP-04 | Pending claims and unpaid invoices are excluded |
| REP-05 | Void in a later month leaves the earlier month unchanged |
| REP-06 | Founder and direct expenses are each counted once |
| REC-01 | After a random sequence of API actions, balances sum to 0 and the section 6 invariant holds |
| REC-02 | Total debits equal total credits |
| MIG-01 | Dry run writes nothing |
| MIG-02 | Running the backfill twice gives identical data |
| MIG-03 | An unmapped reimbursement or direct expense stops the run with a list |
| MIG-04 | A reimbursed fixture (the C1 example) ends with all balances 0 |

---

## 12. Definition of done

- All tests in section 11 pass.
- Balances sum to exactly 0 and reconciliation shows 0.00 for every founder.
- No money logic remains that reads the old formula, contribution or withdrawal tables, or matches founders by display name.
- The algorithm document is updated to match the code.
- All founders have approved the migration difference report.
