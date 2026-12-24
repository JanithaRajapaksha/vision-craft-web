"""add_shared_events_and_audit_columns

Adds the Splitwise-style shared event tables (shared_events, shared_event_entries,
direct_expenses), PostgreSQL sequence shared_events_seq, partial unique index on
active (source_type, source_id), and split/idempotency/void/active_from columns.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-24 12:41:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgres():
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS shared_events_seq START WITH 1 INCREMENT BY 1"))

    # 1. direct_expenses (lockable source table for direct company expenses paid by a founder)
    op.create_table(
        "direct_expenses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("expense_number", sa.String(length=50), nullable=False),
        sa.Column("paid_by_founder_id", sa.String(length=36), nullable=False),
        sa.Column("expense_account_id", sa.String(length=36), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("vendor", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("receipt_reference", sa.String(length=100), nullable=True),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("split_method", sa.String(length=20), nullable=False),
        sa.Column("split_inputs", sa.JSON(), nullable=True),
        sa.Column("created_by_id", sa.String(length=36), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(length=36), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="chk_direct_expenses_amount_positive"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["expense_account_id"], ["accounts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["paid_by_founder_id"], ["founders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_direct_expenses_expense_number"), "direct_expenses", ["expense_number"], unique=True)
    op.create_index(op.f("ix_direct_expenses_paid_by_founder_id"), "direct_expenses", ["paid_by_founder_id"], unique=False)

    # 2. shared_events
    op.create_table(
        "shared_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("actor_founder_id", sa.String(length=36), nullable=False),
        sa.Column("counterparty_founder_id", sa.String(length=36), nullable=True),
        sa.Column("split_method", sa.String(length=20), nullable=True),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("reversal_of_id", sa.String(length=36), nullable=True),
        sa.Column("journal_entry_id", sa.String(length=36), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="chk_shared_events_amount_positive"),
        sa.CheckConstraint("kind IN ('EXPENSE', 'INCOME', 'TRANSFER')", name="chk_shared_events_kind_valid"),
        sa.ForeignKeyConstraint(["actor_founder_id"], ["founders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["counterparty_founder_id"], ["founders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["journal_entry_id"], ["journal_entries.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reversal_of_id"], ["shared_events.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reversal_of_id"),
    )
    op.create_index(op.f("ix_shared_events_actor_founder_id"), "shared_events", ["actor_founder_id"], unique=False)
    op.create_index(op.f("ix_shared_events_counterparty_founder_id"), "shared_events", ["counterparty_founder_id"], unique=False)
    op.create_index(op.f("ix_shared_events_journal_entry_id"), "shared_events", ["journal_entry_id"], unique=False)
    op.create_index(op.f("ix_shared_events_kind"), "shared_events", ["kind"], unique=False)
    op.create_index(op.f("ix_shared_events_occurred_on"), "shared_events", ["occurred_on"], unique=False)
    op.create_index(op.f("ix_shared_events_seq"), "shared_events", ["seq"], unique=True)
    op.create_index(
        "uq_shared_events_active_source",
        "shared_events",
        ["source_type", "source_id"],
        unique=True,
        postgresql_where=sa.text("reversal_of_id IS NULL"),
        sqlite_where=sa.text("reversal_of_id IS NULL"),
    )

    # 3. shared_event_entries
    op.create_table(
        "shared_event_entries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("founder_id", sa.String(length=36), nullable=False),
        sa.Column("share_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("net_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["shared_events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["founder_id"], ["founders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "founder_id", name="uq_shared_event_entries_event_founder"),
    )
    op.create_index(op.f("ix_shared_event_entries_event_id"), "shared_event_entries", ["event_id"], unique=False)
    op.create_index(op.f("ix_shared_event_entries_founder_id"), "shared_event_entries", ["founder_id"], unique=False)

    # 4. founders.active_from
    with op.batch_alter_table("founders") as batch_op:
        batch_op.add_column(sa.Column("active_from", sa.Date(), nullable=True))
    op.execute(sa.text("UPDATE founders SET active_from = DATE(created_at) WHERE active_from IS NULL"))

    # 5. founder_personal_expenses split & void columns
    with op.batch_alter_table("founder_personal_expenses") as batch_op:
        batch_op.add_column(sa.Column("split_method", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("split_inputs", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("voided_by", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("void_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_founder_personal_expenses_voided_by", "users", ["voided_by"], ["id"], ondelete="SET NULL"
        )

    # 6. customer_payment_receipts idempotency & void columns
    with op.batch_alter_table("customer_payment_receipts") as batch_op:
        batch_op.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("request_fingerprint", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("voided_by", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("void_reason", sa.Text(), nullable=True))
        batch_op.create_index(
            op.f("ix_customer_payment_receipts_idempotency_key"), ["idempotency_key"], unique=True
        )
        batch_op.create_foreign_key(
            "fk_customer_payment_receipts_voided_by", "users", ["voided_by"], ["id"], ondelete="SET NULL"
        )

    # 7. founder_settlements reject audit columns
    with op.batch_alter_table("founder_settlements") as batch_op:
        batch_op.add_column(sa.Column("rejected_by_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("reject_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_founder_settlements_rejected_by_id", "users", ["rejected_by_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("founder_settlements") as batch_op:
        batch_op.drop_constraint("fk_founder_settlements_rejected_by_id", type_="foreignkey")
        batch_op.drop_column("reject_reason")
        batch_op.drop_column("rejected_at")
        batch_op.drop_column("rejected_by_id")

    with op.batch_alter_table("customer_payment_receipts") as batch_op:
        batch_op.drop_constraint("fk_customer_payment_receipts_voided_by", type_="foreignkey")
        batch_op.drop_index(op.f("ix_customer_payment_receipts_idempotency_key"))
        batch_op.drop_column("void_reason")
        batch_op.drop_column("voided_by")
        batch_op.drop_column("voided_at")
        batch_op.drop_column("request_fingerprint")
        batch_op.drop_column("idempotency_key")

    with op.batch_alter_table("founder_personal_expenses") as batch_op:
        batch_op.drop_constraint("fk_founder_personal_expenses_voided_by", type_="foreignkey")
        batch_op.drop_column("void_reason")
        batch_op.drop_column("voided_by")
        batch_op.drop_column("voided_at")
        batch_op.drop_column("split_inputs")
        batch_op.drop_column("split_method")

    with op.batch_alter_table("founders") as batch_op:
        batch_op.drop_column("active_from")

    op.drop_table("shared_event_entries")
    op.drop_index("uq_shared_events_active_source", table_name="shared_events")
    op.drop_table("shared_events")
    op.drop_table("direct_expenses")

    if _is_postgres():
        op.execute(sa.text("DROP SEQUENCE IF EXISTS shared_events_seq"))
