"""Shared-event posting service.

Single transactional boundary for EXPENSE, INCOME, TRANSFER, and REVERSAL events.
Callers own the enclosing database transaction (this module NEVER calls db.commit()).
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DomainException, EntityNotFoundError
from app.modules.accounting.ledger_service import LedgerService
from app.modules.accounting.models import Account
from app.modules.founders.models import (
    Founder,
    SharedEvent,
    SharedEventEntry,
    SharedEventKind,
    SplitMethod,
)
from app.modules.founders.split_engine import (
    expense_entries,
    income_entries,
    reverse_entries,
    split_equal,
    split_exact,
    split_percent,
    split_weighted,
    to_cents,
    transfer_entries,
)

COLOMBO_TZ = ZoneInfo("Asia/Colombo")

ORDER_TYPE_REVENUE_ACCOUNT_CODE: dict[str, str] = {
    "3D_PRINTING": "4010",
    "PCB_PRINTING": "4020",
    "ENGINEERING": "4040",
}
DEFAULT_REVENUE_ACCOUNT_CODE = "4090"  # Miscellaneous Revenue


class EventConflictError(DomainException):
    """Raised on conflicting event operations (e.g. reversing a reversal or double void)."""

    def __init__(self, message: str, code: str = "EVENT_CONFLICT"):
        super().__init__(message, code=code)


def today_colombo() -> date:
    return datetime.now(COLOMBO_TZ).date()


def to_colombo_date(dt: datetime) -> date:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(COLOMBO_TZ).date()


def from_cents(cents: int) -> Decimal:
    return (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))


def revenue_account_code_for_order_type(order_type: Optional[str]) -> str:
    if not order_type:
        return DEFAULT_REVENUE_ACCOUNT_CODE
    return ORDER_TYPE_REVENUE_ACCOUNT_CODE.get(order_type.upper(), DEFAULT_REVENUE_ACCOUNT_CODE)


async def _next_seq(db: AsyncSession) -> int:
    if db.bind and db.bind.dialect.name == "postgresql":
        val = (await db.execute(text("SELECT nextval('shared_events_seq')"))).scalar_one()
        return int(val)
    max_seq = (await db.execute(select(func.coalesce(func.max(SharedEvent.seq), 0)))).scalar_one()
    return int(max_seq) + 1


async def _get_active_founders_for_date(db: AsyncSession, occurred_on: date) -> list[Founder]:
    stmt = (
        select(Founder)
        .where(
            Founder.is_active.is_(True),
            (Founder.active_from.is_(None)) | (Founder.active_from <= occurred_on),
        )
        .order_by(Founder.created_at, Founder.id)
    )
    founders = list((await db.execute(stmt)).scalars().all())
    if founders:
        return founders

    # If the event is backdated before all founders' active_from dates (e.g. entered
    # for a date prior to when accounts were initially seeded), fall back to all active founders.
    fallback_stmt = (
        select(Founder)
        .where(Founder.is_active.is_(True))
        .order_by(Founder.created_at, Founder.id)
    )
    return list((await db.execute(fallback_stmt)).scalars().all())


def _compute_shares_cents(
    *,
    kind: str,
    total_cents: int,
    split_method: str,
    default_members: list[str],
    default_weights_bp: dict[str, int],
    split_inputs: Optional[dict],
    offset: int,
) -> dict[str, int]:
    inputs = split_inputs or {}
    if split_method == SplitMethod.EQUAL.value:
        members = inputs.get("members") or default_members
        return split_equal(total_cents, list(members), offset=offset)
    if split_method == SplitMethod.EXACT.value:
        raw = inputs.get("amounts")
        if not isinstance(raw, dict) or not raw:
            raise DomainException("EXACT split requires non-empty 'amounts' mapping.")
        amounts_cents = {fid: to_cents(Decimal(str(val))) for fid, val in raw.items()}
        return split_exact(total_cents, amounts_cents)
    if split_method == SplitMethod.PERCENT.value:
        raw = inputs.get("basis_points")
        if raw is None and kind == SharedEventKind.INCOME.value:
            return split_percent(total_cents, default_weights_bp)
        if not isinstance(raw, dict) or not raw:
            raise DomainException("PERCENT split requires non-empty 'basis_points' mapping.")
        return split_percent(total_cents, {k: int(v) for k, v in raw.items()})
    if split_method == SplitMethod.SHARES.value:
        raw = inputs.get("weights")
        if not isinstance(raw, dict) or not raw:
            raise DomainException("SHARES split requires non-empty 'weights' mapping.")
        return split_weighted(total_cents, {k: int(v) for k, v in raw.items()})
    raise DomainException(f"Unsupported split_method '{split_method}'.")


async def post_shared_event(
    db: AsyncSession,
    *,
    kind: str,
    amount: Decimal,
    actor_founder_id: str,
    source_type: str,
    source_id: str,
    description: str,
    occurred_on: Optional[date] = None,
    counterparty_founder_id: Optional[str] = None,
    ledger_account_id: Optional[str] = None,
    split_method: Optional[str] = None,
    split_inputs: Optional[dict] = None,
    created_by: Optional[str] = None,
    source_document: Optional[str] = None,
    journal_entry_number: Optional[str] = None,
    existing_journal_entry_id: Optional[str] = None,
) -> SharedEvent:
    """Post a single immutable SharedEvent with balanced entries and journal entry.

    Steps:
      1. Caller must have already locked the source row (SELECT ... FOR UPDATE).
      2. If an active (non-reversal) event already exists for (source_type, source_id), return it.
      3. Validate founders, positive 2-decimal amount, business date (Asia/Colombo), and split.
      4. Compute shares and net balance entries via split_engine (seq as equal-split offset).
      5. Post balanced JournalEntry (locking accounts in sorted ID order), unless linking existing JE.
      6. Insert SharedEvent and SharedEventEntry rows (asserting SUM(net_amount) == 0).
      7. Flush only — never commit inside this helper.
    """
    # Step 2: idempotency check for (source_type, source_id)
    existing_stmt = select(SharedEvent).where(
        SharedEvent.source_type == source_type,
        SharedEvent.source_id == source_id,
        SharedEvent.reversal_of_id.is_(None),
    )
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()
    if existing:
        return existing

    if kind not in (SharedEventKind.EXPENSE.value, SharedEventKind.INCOME.value, SharedEventKind.TRANSFER.value):
        raise DomainException(f"Invalid shared event kind '{kind}'.")

    try:
        total_cents = to_cents(Decimal(str(amount)))
    except ValueError as exc:
        raise DomainException(str(exc)) from exc
    if total_cents <= 0:
        raise DomainException("Event amount must be positive.")

    event_date = occurred_on or today_colombo()
    actor = (await db.execute(select(Founder).where(Founder.id == actor_founder_id))).scalar_one_or_none()
    if not actor:
        raise EntityNotFoundError("Founder", actor_founder_id)

    counterparty: Optional[Founder] = None
    if kind == SharedEventKind.TRANSFER.value:
        if not counterparty_founder_id:
            raise DomainException("TRANSFER event requires counterparty_founder_id.")
        counterparty = (
            await db.execute(select(Founder).where(Founder.id == counterparty_founder_id))
        ).scalar_one_or_none()
        if not counterparty:
            raise EntityNotFoundError("Founder", counterparty_founder_id)
        if actor.id == counterparty.id:
            raise DomainException("Transfer sender and recipient must differ.")
    else:
        if counterparty_founder_id is not None:
            raise DomainException(f"{kind} event must not specify counterparty_founder_id.")
        if not ledger_account_id and not existing_journal_entry_id:
            raise DomainException(f"{kind} event requires ledger_account_id.")

    # Allocate seq before split_equal so offset rotates deterministically
    seq = await _next_seq(db)

    if kind == SharedEventKind.TRANSFER.value:
        effective_split_method = None
        shares_cents: dict[str, int] = {}
        try:
            entries_cents = transfer_entries(actor.id, counterparty.id, total_cents)
        except ValueError as exc:
            raise DomainException(str(exc)) from exc
    else:
        active_founders = await _get_active_founders_for_date(db, event_date)
        if not active_founders:
            raise DomainException("No active founders available for event date.")
        default_members = [f.id for f in active_founders]
        default_weights_bp = {
            f.id: int((f.ownership_percentage * Decimal(100)).to_integral_value()) for f in active_founders
        }
        effective_split_method = split_method or (
            SplitMethod.PERCENT.value
            if kind == SharedEventKind.INCOME.value and sum(default_weights_bp.values()) == 10_000
            else SplitMethod.EQUAL.value
        )
        try:
            shares_cents = _compute_shares_cents(
                kind=kind,
                total_cents=total_cents,
                split_method=effective_split_method,
                default_members=default_members,
                default_weights_bp=default_weights_bp,
                split_inputs=split_inputs,
                offset=seq,
            )
        except ValueError as exc:
            raise DomainException(str(exc)) from exc

        # Ensure every participant founder exists
        participant_ids = set(shares_cents.keys())
        found_ids = set(
            (await db.execute(select(Founder.id).where(Founder.id.in_(participant_ids)))).scalars().all()
        )
        missing = participant_ids - found_ids
        if missing:
            raise EntityNotFoundError("Founder", sorted(missing)[0])

        if kind == SharedEventKind.EXPENSE.value:
            entries_cents = expense_entries(actor.id, shares_cents)
        else:
            entries_cents = income_entries(actor.id, shares_cents)

    # Hard invariant before touching ledger or DB
    if sum(entries_cents.values()) != 0:
        raise DomainException("Shared event entries must sum to exactly 0.")

    # Step 5: Post balanced journal entry (or link existing)
    if existing_journal_entry_id:
        je_id = existing_journal_entry_id
    else:
        amount_dec = from_cents(total_cents)
        je_num = journal_entry_number or f"JE-SE-{seq:06d}-{uuid.uuid4().hex[:6].upper()}"
        src_doc = source_document or f"{source_type}:{source_id}"
        if kind == SharedEventKind.EXPENSE.value:
            je_lines = [
                {
                    "account_id": ledger_account_id,
                    "debit": amount_dec,
                    "credit": Decimal("0.00"),
                    "memo": description,
                },
                {
                    "account_id": actor.payable_account_id,
                    "debit": Decimal("0.00"),
                    "credit": amount_dec,
                    "memo": f"Current({actor.display_name}) - {description}",
                    "partner_id": actor.id,
                },
            ]
        elif kind == SharedEventKind.INCOME.value:
            je_lines = [
                {
                    "account_id": actor.payable_account_id,
                    "debit": amount_dec,
                    "credit": Decimal("0.00"),
                    "memo": f"Current({actor.display_name}) - {description}",
                    "partner_id": actor.id,
                },
                {
                    "account_id": ledger_account_id,
                    "debit": Decimal("0.00"),
                    "credit": amount_dec,
                    "memo": description,
                },
            ]
        else:  # TRANSFER
            je_lines = [
                {
                    "account_id": counterparty.payable_account_id,
                    "debit": amount_dec,
                    "credit": Decimal("0.00"),
                    "memo": f"Transfer received by {counterparty.display_name} from {actor.display_name}",
                    "partner_id": counterparty.id,
                },
                {
                    "account_id": actor.payable_account_id,
                    "debit": Decimal("0.00"),
                    "credit": amount_dec,
                    "memo": f"Transfer sent by {actor.display_name} to {counterparty.display_name}",
                    "partner_id": actor.id,
                },
            ]

        je = await LedgerService.post_journal_entry(
            db=db,
            entry_number=je_num,
            description=description,
            lines_data=je_lines,
            entry_date=event_date,
            source_document=src_doc,
            posted_by_id=created_by,
        )
        je_id = je.id

    # Step 6: Persist SharedEvent and SharedEventEntry rows
    event = SharedEvent(
        id=str(uuid.uuid4()),
        seq=seq,
        kind=kind,
        amount=from_cents(total_cents),
        actor_founder_id=actor.id,
        counterparty_founder_id=counterparty.id if counterparty else None,
        split_method=effective_split_method,
        occurred_on=event_date,
        source_type=source_type,
        source_id=source_id,
        reversal_of_id=None,
        journal_entry_id=je_id,
        created_by=created_by,
    )
    db.add(event)
    await db.flush()

    for founder_id, net_cents in entries_cents.items():
        share_cents = shares_cents.get(founder_id, 0)
        db.add(
            SharedEventEntry(
                id=str(uuid.uuid4()),
                event_id=event.id,
                founder_id=founder_id,
                share_amount=from_cents(share_cents),
                net_amount=from_cents(net_cents),
            )
        )

    await db.flush()
    return event


async def reverse_shared_event(
    db: AsyncSession,
    *,
    original_event_id: str,
    reason: str,
    reversed_by: Optional[str] = None,
    occurred_on: Optional[date] = None,
) -> SharedEvent:
    """Post a reversal event negating original_event_id and swapping its journal entry lines.

    Does NOT commit — caller owns the enclosing transaction.
    """
    if not reason or not reason.strip():
        raise DomainException("A reversal reason is required.")

    stmt = select(SharedEvent).where(SharedEvent.id == original_event_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    original = (await db.execute(stmt)).scalar_one_or_none()
    if not original:
        raise EntityNotFoundError("SharedEvent", original_event_id)

    if original.reversal_of_id is not None:
        raise EventConflictError("A reversing event cannot be reversed.", code="CANNOT_REVERSE_REVERSAL")

    already_reversed = (
        await db.execute(
            select(SharedEvent.id).where(SharedEvent.reversal_of_id == original.id).limit(1)
        )
    ).scalar_one_or_none()
    if already_reversed:
        raise EventConflictError("This event has already been reversed.", code="ALREADY_REVERSED")

    orig_entries = list(
        (
            await db.execute(
                select(SharedEventEntry).where(SharedEventEntry.event_id == original.id)
            )
        )
        .scalars()
        .all()
    )
    negated_net = reverse_entries({e.founder_id: to_cents(e.net_amount) for e in orig_entries})
    if sum(negated_net.values()) != 0:
        raise DomainException("Reversed event entries must sum to exactly 0.")

    rev_date = occurred_on or today_colombo()
    seq = await _next_seq(db)
    je_rev = await LedgerService.create_reversal_entry(
        db=db,
        original_entry_id=original.journal_entry_id,
        reversal_entry_number=f"JE-REV-SE-{seq:06d}-{uuid.uuid4().hex[:6].upper()}",
        reason=reason.strip(),
        reversed_by_user_id=reversed_by,
        entry_date=rev_date,
        allow_linked_event=True,
    )

    reversal = SharedEvent(
        id=str(uuid.uuid4()),
        seq=seq,
        kind=original.kind,
        amount=original.amount,
        actor_founder_id=original.actor_founder_id,
        counterparty_founder_id=original.counterparty_founder_id,
        split_method=original.split_method,
        occurred_on=rev_date,
        source_type=original.source_type,
        source_id=original.source_id,
        reversal_of_id=original.id,
        journal_entry_id=je_rev.id,
        created_by=reversed_by,
    )
    db.add(reversal)
    await db.flush()

    for orig_entry in orig_entries:
        db.add(
            SharedEventEntry(
                id=str(uuid.uuid4()),
                event_id=reversal.id,
                founder_id=orig_entry.founder_id,
                share_amount=-orig_entry.share_amount,
                net_amount=-orig_entry.net_amount,
            )
        )

    await db.flush()
    return reversal


async def get_founder_balances_cents(db: AsyncSession) -> dict[str, int]:
    """Compute live founder balances in exact integer cents from shared_event_entries."""
    founders = list((await db.execute(select(Founder.id).order_by(Founder.created_at, Founder.id))).scalars().all())
    result = {fid: 0 for fid in founders}

    rows = (
        await db.execute(
            select(
                SharedEventEntry.founder_id,
                func.coalesce(func.sum(SharedEventEntry.net_amount), Decimal("0.00")),
            ).group_by(SharedEventEntry.founder_id)
        )
    ).all()
    for fid, total in rows:
        result[fid] = to_cents(Decimal(str(total)))
    return result
