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
