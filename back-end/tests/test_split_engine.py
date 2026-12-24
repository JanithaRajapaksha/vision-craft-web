import itertools
import random
from decimal import Decimal

import pytest

from app.modules.founders.split_engine import (
    balances,
    expense_entries,
    income_entries,
    reverse_entries,
    simplify,
    split_equal,
    split_exact,
    split_percent,
    split_weighted,
    to_cents,
    transfer_entries,
)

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
