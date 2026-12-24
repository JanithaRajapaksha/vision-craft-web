"""Phase 2 tests for shared-event posting service, atomicity, and PostgreSQL constraints.

Runs against the dedicated PostgreSQL test database (visioncraft_test) when reachable.
"""
import asyncio
from datetime import date
from decimal import Decimal
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.exceptions import DomainException
from app.core.security import get_password_hash
from app.modules.accounting.ledger_service import LedgerService, LinkedEventReversalError
from app.modules.accounting.models import Account, JournalEntry, JournalEntryLine
from app.modules.auth.models import User, UserRole
from app.modules.founders.models import (
    Founder,
    SharedEvent,
    SharedEventEntry,
    SharedEventKind,
    SplitMethod,
)
from app.modules.founders.posting_service import (
    EventConflictError,
    get_founder_balances_cents,
    post_shared_event,
    revenue_account_code_for_order_type,
    reverse_shared_event,
)
from app.seed import DEFAULT_PASSWORD, PARTNERS, STANDARD_COA

PG_TEST_URL = "postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_test"


@pytest_asyncio.fixture(scope="function")
async def pg_session_factory():
    """Reset visioncraft_test data (preserving migrated schema) and seed 4 founders + COA."""
    engine = create_async_engine(PG_TEST_URL, poolclass=NullPool)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)

    async with factory() as session:
        # Clean test rows in FK order without dropping Alembic-managed schema
        for table in (
            "shared_event_entries",
            "shared_events",
            "direct_expenses",
            "customer_payment_receipts",
            "founder_settlements",
            "founder_withdrawals",
            "founder_contributions",
            "founder_profit_shares",
            "profit_distribution_runs",
            "founder_personal_expenses",
            "journal_entry_lines",
            "journal_entries",
            "founders",
            "audit_logs",
            "users",
            "accounts",
        ):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.execute(text("ALTER SEQUENCE shared_events_seq RESTART WITH 1"))

        acc_map: dict[str, Account] = {}
        for code, name, classification in STANDARD_COA:
            acc = Account(
                id=str(uuid.uuid4()),
                code=code,
                name=name,
                classification=classification,
                current_balance=Decimal("0.00"),
            )
            session.add(acc)
            await session.flush()
            acc_map[code] = acc

        for p in PARTNERS:
            u = User(
                id=str(uuid.uuid4()),
                email=p["email"],
                password_hash=get_password_hash(DEFAULT_PASSWORD),
                full_name=p["name"],
                role=UserRole.FOUNDER.value,
            )
            session.add(u)
            await session.flush()
            session.add(
                Founder(
                    id=str(uuid.uuid4()),
                    user_id=u.id,
                    display_name=p["name"],
                    ownership_percentage=Decimal("25.00"),
                    profit_share_percentage=Decimal("25.00"),
                    capital_account_id=acc_map[p["capital_code"]].id,
                    drawings_account_id=acc_map[p["drawings_code"]].id,
                    payable_account_id=acc_map[p["payable_code"]].id,
                    active_from=date(2026, 1, 1),
                    is_active=True,
                )
            )
        await session.commit()

    yield factory
    await engine.dispose()


async def _load_ctx(session: AsyncSession):
    founders = {
        f.display_name: f
        for f in (await session.execute(select(Founder))).scalars().all()
    }
    accounts = {
        a.code: a
        for a in (await session.execute(select(Account))).scalars().all()
    }
    return founders, accounts


def test_revenue_account_code_mapping():
    assert revenue_account_code_for_order_type("3D_PRINTING") == "4010"
    assert revenue_account_code_for_order_type("PCB_PRINTING") == "4020"
    assert revenue_account_code_for_order_type("ENGINEERING") == "4040"
    assert revenue_account_code_for_order_type("MIXED") == "4090"
    assert revenue_account_code_for_order_type("UNKNOWN") == "4090"
    assert revenue_account_code_for_order_type(None) == "4090"


@pytest.mark.asyncio
async def test_pg_post_expense_income_transfer_and_reconcile(pg_session_factory):
    async with pg_session_factory() as db:
        founders, accounts = await _load_ctx(db)
        a, b, c, d = founders["Janitha"], founders["Lalitha"], founders["Thakshila"], founders["Melanka"]

        e1 = await post_shared_event(
            db,
            kind=SharedEventKind.EXPENSE.value,
            amount=Decimal("4000.00"),
            actor_founder_id=a.id,
            ledger_account_id=accounts["5010"].id,
            source_type="EXPENSE_CLAIM",
            source_id="claim-1",
            description="Filament purchase",
            occurred_on=date(2026, 12, 24),
        )
        e2 = await post_shared_event(
            db,
            kind=SharedEventKind.INCOME.value,
            amount=Decimal("10000.00"),
            actor_founder_id=b.id,
            ledger_account_id=accounts["4020"].id,
            source_type="PAYMENT_RECEIPT",
            source_id="rcpt-1",
            description="PCB order payment",
            occurred_on=date(2026, 12, 24),
        )
        e3 = await post_shared_event(
            db,
            kind=SharedEventKind.TRANSFER.value,
            amount=Decimal("5500.00"),
            actor_founder_id=b.id,
            counterparty_founder_id=a.id,
            source_type="SETTLEMENT",
            source_id="settle-1",
            description="B settles A",
            occurred_on=date(2026, 12, 24),
        )
        # Reversal of an odd-cent expense leaves zero net effect
        e4 = await post_shared_event(
            db,
            kind=SharedEventKind.EXPENSE.value,
            amount=Decimal("100.01"),
            actor_founder_id=c.id,
            ledger_account_id=accounts["6010"].id,
            source_type="DIRECT_EXPENSE",
            source_id="dir-odd",
            description="Odd cent expense",
            occurred_on=date(2026, 12, 24),
            split_method=SplitMethod.EQUAL.value,
        )
        await reverse_shared_event(db, original_event_id=e4.id, reason="Mistake")
        await db.commit()

        assert [e1.seq, e2.seq, e3.seq, e4.seq] == [1, 2, 3, 4]

        bal = await get_founder_balances_cents(db)
        assert bal == {a.id: 0, b.id: -300000, c.id: 150000, d.id: 150000}
        assert sum(bal.values()) == 0

        # Section 6 reconciliation invariant: balance = Current(f) + income_share - expense_share
        for f in (a, b, c, d):
            current = (await db.execute(select(Account.current_balance).where(Account.id == f.payable_account_id))).scalar_one()
            inc_share = (await db.execute(
                select(func.coalesce(func.sum(SharedEventEntry.share_amount), Decimal("0.00")))
                .join(SharedEvent, SharedEventEntry.event_id == SharedEvent.id)
                .where(SharedEventEntry.founder_id == f.id, SharedEvent.kind == SharedEventKind.INCOME.value)
            )).scalar_one()
            exp_share = (await db.execute(
                select(func.coalesce(func.sum(SharedEventEntry.share_amount), Decimal("0.00")))
                .join(SharedEvent, SharedEventEntry.event_id == SharedEvent.id)
                .where(SharedEventEntry.founder_id == f.id, SharedEvent.kind == SharedEventKind.EXPENSE.value)
            )).scalar_one()
            expected = current + inc_share - exp_share
            assert Decimal(bal[f.id]) / Decimal(100) == expected

        # REC-02: total debits == total credits
        dr, cr = (await db.execute(
            select(func.sum(JournalEntryLine.debit), func.sum(JournalEntryLine.credit))
        )).one()
        assert dr == cr and dr > Decimal("0.00")


@pytest.mark.asyncio
async def test_pg_idempotency_and_partial_unique_index(pg_session_factory):
    async with pg_session_factory() as db:
        founders, accounts = await _load_ctx(db)
        a = founders["Janitha"]

        first = await post_shared_event(
            db,
            kind=SharedEventKind.EXPENSE.value,
            amount=Decimal("500.00"),
            actor_founder_id=a.id,
            ledger_account_id=accounts["5010"].id,
            source_type="EXPENSE_CLAIM",
            source_id="claim-dup",
            description="Once only",
        )
        second = await post_shared_event(
            db,
            kind=SharedEventKind.EXPENSE.value,
            amount=Decimal("500.00"),
            actor_founder_id=a.id,
            ledger_account_id=accounts["5010"].id,
            source_type="EXPENSE_CLAIM",
            source_id="claim-dup",
            description="Once only retry",
        )
        await db.commit()
        assert first.id == second.id
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 1

        # Directly bypassing helper must hit uq_shared_events_active_source
        db.add(
            SharedEvent(
                id=str(uuid.uuid4()),
                seq=999,
                kind=SharedEventKind.EXPENSE.value,
                amount=Decimal("500.00"),
                actor_founder_id=a.id,
                occurred_on=date(2026, 12, 24),
                source_type="EXPENSE_CLAIM",
                source_id="claim-dup",
                journal_entry_id=first.journal_entry_id,
            )
        )
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()


@pytest.mark.asyncio
async def test_pg_atomicity_when_journal_posting_fails(pg_session_factory, monkeypatch):
    async with pg_session_factory() as db:
        founders, accounts = await _load_ctx(db)
        a = founders["Janitha"]

        async def boom(*args, **kwargs):
            raise RuntimeError("Forced JE failure")

        monkeypatch.setattr(LedgerService, "post_journal_entry", boom)

        with pytest.raises(RuntimeError, match="Forced JE failure"):
            await post_shared_event(
                db,
                kind=SharedEventKind.EXPENSE.value,
                amount=Decimal("2500.00"),
                actor_founder_id=a.id,
                ledger_account_id=accounts["5010"].id,
                source_type="EXPENSE_CLAIM",
                source_id="claim-fail",
                description="Should roll back",
            )
        await db.rollback()

        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(SharedEventEntry.id)))).scalar_one() == 0
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 0
        bal = await get_founder_balances_cents(db)
        assert all(v == 0 for v in bal.values())


@pytest.mark.asyncio
async def test_pg_reversal_guards_and_linked_je_block(pg_session_factory):
    async with pg_session_factory() as db:
        founders, accounts = await _load_ctx(db)
        actor_id = founders["Janitha"].id
        exp_acc_id = accounts["5010"].id

        ev = await post_shared_event(
            db,
            kind=SharedEventKind.EXPENSE.value,
            amount=Decimal("1000.00"),
            actor_founder_id=actor_id,
            ledger_account_id=exp_acc_id,
            source_type="EXPENSE_CLAIM",
            source_id="claim-rev",
            description="To reverse",
        )
        ev_id = ev.id
        ev_je_id = ev.journal_entry_id
        await db.commit()

        # Generic reversal via LedgerService must be blocked
        with pytest.raises(LinkedEventReversalError):
            await LedgerService.create_reversal_entry(
                db,
                original_entry_id=ev_je_id,
                reversal_entry_number="JE-REV-BAD",
                reason="Direct reversal disallowed",
            )
        await db.rollback()

        rev = await reverse_shared_event(db, original_event_id=ev_id, reason="Valid void")
        rev_id = rev.id
        await db.commit()

        # Double reversal blocked
        with pytest.raises(EventConflictError):
            await reverse_shared_event(db, original_event_id=ev_id, reason="Again")
        await db.rollback()

        # Reversing a reversal blocked
        with pytest.raises(EventConflictError):
            await reverse_shared_event(db, original_event_id=rev_id, reason="Undo undo")
        await db.rollback()

        # Three-decimal amount rejected
        with pytest.raises(DomainException):
            await post_shared_event(
                db,
                kind=SharedEventKind.EXPENSE.value,
                amount=Decimal("10.005"),
                actor_founder_id=actor_id,
                ledger_account_id=exp_acc_id,
                source_type="DIRECT_EXPENSE",
                source_id="dir-3dp",
                description="Invalid precision",
            )


@pytest.mark.asyncio
async def test_pg_concurrent_duplicate_source_allows_only_one(pg_session_factory):
    async with pg_session_factory() as db:
        founders, accounts = await _load_ctx(db)
        actor_id = founders["Janitha"].id
        exp_acc_id = accounts["5010"].id

    async def attempt():
        async with pg_session_factory() as session:
            try:
                ev = await post_shared_event(
                    session,
                    kind=SharedEventKind.EXPENSE.value,
                    amount=Decimal("1200.00"),
                    actor_founder_id=actor_id,
                    ledger_account_id=exp_acc_id,
                    source_type="EXPENSE_CLAIM",
                    source_id="claim-race",
                    description="Concurrent attempt",
                )
                await session.commit()
                return ("ok", ev.id)
            except IntegrityError:
                await session.rollback()
                return ("conflict", None)

    results = await asyncio.gather(attempt(), attempt())
    outcomes = sorted(r[0] for r in results)
    assert outcomes in (["conflict", "ok"], ["ok", "ok"])

    async with pg_session_factory() as db:
        assert (await db.execute(select(func.count(SharedEvent.id)))).scalar_one() == 1
        assert (await db.execute(select(func.count(JournalEntry.id)))).scalar_one() == 1
