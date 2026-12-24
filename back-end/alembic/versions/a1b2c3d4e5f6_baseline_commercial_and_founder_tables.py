"""baseline_commercial_and_founder_tables

Captures tables created outside the initial Alembic revision (cad_models,
slicing_jobs, clients, business_settings, quotations, quotation_items, orders,
order_items, invoices, founder_settlements, founder_contributions,
founder_withdrawals, customer_payment_receipts).

Idempotent per-table checks allow running safely against both an empty DB
(after 79b4512c92d3) and the existing visioncraft_db (which already contains
cad_models and slicing_jobs).

Revision ID: a1b2c3d4e5f6
Revises: 79b4512c92d3
Create Date: 2026-12-24 12:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "79b4512c92d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _is_sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def upgrade() -> None:
    existing = _tables()

    if "cad_models" not in existing:
        op.create_table(
            "cad_models",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("original_filename", sa.String(length=255), nullable=False),
            sa.Column("stored_file_path", sa.String(length=500), nullable=False),
            sa.Column("file_format", sa.String(length=20), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("sha256_hash", sa.String(length=64), nullable=False),
            sa.Column("bounding_box_x_mm", sa.Numeric(precision=8, scale=2), nullable=False),
            sa.Column("bounding_box_y_mm", sa.Numeric(precision=8, scale=2), nullable=False),
            sa.Column("bounding_box_z_mm", sa.Numeric(precision=8, scale=2), nullable=False),
            sa.Column("mesh_volume_cm3", sa.Numeric(precision=10, scale=3), nullable=False),
            sa.Column("triangle_count", sa.Integer(), nullable=False),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    if "slicing_jobs" not in existing:
        op.create_table(
            "slicing_jobs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("cad_model_id", sa.String(length=36), nullable=False),
            sa.Column("slicer_engine", sa.String(length=50), nullable=False),
            sa.Column("layer_height_mm", sa.Numeric(precision=4, scale=2), nullable=False),
            sa.Column("infill_percentage", sa.Integer(), nullable=False),
            sa.Column("material_type", sa.String(length=50), nullable=False),
            sa.Column("support_enabled", sa.Boolean(), nullable=False),
            sa.Column("filament_used_grams", sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column("filament_used_length_mm", sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column("estimated_duration_seconds", sa.Integer(), nullable=False),
            sa.Column("layer_count", sa.Integer(), nullable=False),
            sa.Column("gcode_file_path", sa.String(length=500), nullable=True),
            sa.Column("rate_per_gram_lkr", sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column("calculated_price_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("pricing_breakdown", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["cad_model_id"], ["cad_models.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_slicing_jobs_cad_model_id"), "slicing_jobs", ["cad_model_id"], unique=False)

    if "clients" not in existing:
        op.create_table(
            "clients",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("company_name", sa.String(length=200), nullable=True),
            sa.Column("phone", sa.String(length=50), nullable=True),
            sa.Column("email", sa.String(length=150), nullable=True),
            sa.Column("address", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )

    if "business_settings" not in existing:
        op.create_table(
            "business_settings",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("key", sa.String(length=100), nullable=False),
            sa.Column("value", sa.Text(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_business_settings_key"), "business_settings", ["key"], unique=True)

    if "quotations" not in existing:
        op.create_table(
            "quotations",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("quotation_number", sa.String(length=30), nullable=False),
            sa.Column("client_id", sa.String(length=36), nullable=True),
            sa.Column("customer_name", sa.String(length=200), nullable=False),
            sa.Column("customer_phone", sa.String(length=50), nullable=True),
            sa.Column("customer_email", sa.String(length=150), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("subtotal_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("discount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("total_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("estimated_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("final_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=True),
            sa.Column("price_revision_notes", sa.Text(), nullable=True),
            sa.Column("price_revisions", sa.JSON(), nullable=False),
            sa.Column("technical_details", sa.JSON(), nullable=True),
            sa.Column("approved_by_partner", sa.String(length=100), nullable=True),
            sa.Column("estimate_notice", sa.Text(), nullable=False),
            sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_by_partner", sa.String(length=100), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_quotations_quotation_number"), "quotations", ["quotation_number"], unique=True)

    if "quotation_items" not in existing:
        op.create_table(
            "quotation_items",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("quotation_id", sa.String(length=36), nullable=False),
            sa.Column("slicing_job_id", sa.String(length=36), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("material", sa.String(length=50), nullable=False),
            sa.Column("layer_height_mm", sa.Numeric(precision=4, scale=2), nullable=False),
            sa.Column("filament_grams", sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column("estimated_hours", sa.Numeric(precision=6, scale=2), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("unit_price_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("total_price_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.ForeignKeyConstraint(["quotation_id"], ["quotations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["slicing_job_id"], ["slicing_jobs.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_quotation_items_quotation_id"), "quotation_items", ["quotation_id"], unique=False)

    created_orders = False
    if "orders" not in existing:
        op.create_table(
            "orders",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("order_number", sa.String(length=30), nullable=False),
            sa.Column("quotation_id", sa.String(length=36), nullable=True),
            sa.Column("client_id", sa.String(length=36), nullable=True),
            sa.Column("customer_name", sa.String(length=200), nullable=False),
            sa.Column("customer_phone", sa.String(length=50), nullable=True),
            sa.Column("customer_email", sa.String(length=150), nullable=True),
            sa.Column("order_type", sa.String(length=50), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("payment_status", sa.String(length=30), nullable=False),
            sa.Column("paid_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("payment_method", sa.String(length=100), nullable=True),
            sa.Column("payment_collected_by", sa.String(length=100), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("total_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("estimated_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("final_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=True),
            sa.Column("price_revision_notes", sa.Text(), nullable=True),
            sa.Column("price_revisions", sa.JSON(), nullable=False),
            sa.Column("technical_details", sa.JSON(), nullable=True),
            sa.Column("approved_by_partner", sa.String(length=100), nullable=True),
            sa.Column("invoice_id", sa.String(length=36), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("assigned_partner", sa.String(length=100), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["quotation_id"], ["quotations.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=True)
        created_orders = True

    if "order_items" not in existing:
        op.create_table(
            "order_items",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("order_id", sa.String(length=36), nullable=False),
            sa.Column("slicing_job_id", sa.String(length=36), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("material", sa.String(length=50), nullable=False),
            sa.Column("layer_height_mm", sa.Numeric(precision=4, scale=2), nullable=False),
            sa.Column("filament_grams", sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column("estimated_hours", sa.Numeric(precision=6, scale=2), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("unit_price_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("total_price_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["slicing_job_id"], ["slicing_jobs.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)

    if "invoices" not in existing:
        op.create_table(
            "invoices",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("invoice_number", sa.String(length=30), nullable=False),
            sa.Column("quotation_id", sa.String(length=36), nullable=True),
            sa.Column("order_id", sa.String(length=36), nullable=True),
            sa.Column("customer_name", sa.String(length=200), nullable=False),
            sa.Column("customer_phone", sa.String(length=50), nullable=True),
            sa.Column("customer_email", sa.String(length=150), nullable=True),
            sa.Column("subtotal_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("discount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("total_amount_lkr", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("issue_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_by_partner", sa.String(length=100), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["quotation_id"], ["quotations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("quotation_id"),
        )
        op.create_index(op.f("ix_invoices_invoice_number"), "invoices", ["invoice_number"], unique=True)

    # Add circular FK orders.invoice_id -> invoices.id on PostgreSQL
    if created_orders and not _is_sqlite():
        op.create_foreign_key(
            "fk_orders_invoice_id",
            "orders",
            "invoices",
            ["invoice_id"],
            ["id"],
            ondelete="SET NULL",
        )

    if "founder_settlements" not in existing:
        op.create_table(
            "founder_settlements",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("settlement_number", sa.String(length=50), nullable=False),
            sa.Column("from_founder_id", sa.String(length=36), nullable=False),
            sa.Column("to_founder_id", sa.String(length=36), nullable=False),
            sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("settlement_date", sa.Date(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=50), nullable=False),
            sa.Column("recorded_by_id", sa.String(length=36), nullable=True),
            sa.Column("confirmed_by_id", sa.String(length=36), nullable=True),
            sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["confirmed_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["from_founder_id"], ["founders.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["recorded_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["to_founder_id"], ["founders.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_founder_settlements_from_founder_id"), "founder_settlements", ["from_founder_id"], unique=False)
        op.create_index(op.f("ix_founder_settlements_settlement_number"), "founder_settlements", ["settlement_number"], unique=True)
        op.create_index(op.f("ix_founder_settlements_status"), "founder_settlements", ["status"], unique=False)
        op.create_index(op.f("ix_founder_settlements_to_founder_id"), "founder_settlements", ["to_founder_id"], unique=False)

    if "founder_contributions" not in existing:
        op.create_table(
            "founder_contributions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("contribution_number", sa.String(length=50), nullable=False),
            sa.Column("founder_id", sa.String(length=36), nullable=False),
            sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("contribution_date", sa.Date(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["founder_id"], ["founders.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_founder_contributions_contribution_number"), "founder_contributions", ["contribution_number"], unique=True)
        op.create_index(op.f("ix_founder_contributions_founder_id"), "founder_contributions", ["founder_id"], unique=False)

    if "founder_withdrawals" not in existing:
        op.create_table(
            "founder_withdrawals",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("withdrawal_number", sa.String(length=50), nullable=False),
            sa.Column("founder_id", sa.String(length=36), nullable=False),
            sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("withdrawal_date", sa.Date(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["founder_id"], ["founders.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_founder_withdrawals_founder_id"), "founder_withdrawals", ["founder_id"], unique=False)
        op.create_index(op.f("ix_founder_withdrawals_withdrawal_number"), "founder_withdrawals", ["withdrawal_number"], unique=True)

    if "customer_payment_receipts" not in existing:
        op.create_table(
            "customer_payment_receipts",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("receipt_number", sa.String(length=50), nullable=False),
            sa.Column("order_id", sa.String(length=36), nullable=True),
            sa.Column("invoice_id", sa.String(length=36), nullable=True),
            sa.Column("collected_by_founder_id", sa.String(length=36), nullable=False),
            sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column("payment_method", sa.String(length=100), nullable=False),
            sa.Column("payment_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("recorded_by_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["collected_by_founder_id"], ["founders.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["recorded_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_customer_payment_receipts_collected_by_founder_id"), "customer_payment_receipts", ["collected_by_founder_id"], unique=False)
        op.create_index(op.f("ix_customer_payment_receipts_invoice_id"), "customer_payment_receipts", ["invoice_id"], unique=False)
        op.create_index(op.f("ix_customer_payment_receipts_order_id"), "customer_payment_receipts", ["order_id"], unique=False)
        op.create_index(op.f("ix_customer_payment_receipts_receipt_number"), "customer_payment_receipts", ["receipt_number"], unique=True)


def downgrade() -> None:
    existing = _tables()

    if "customer_payment_receipts" in existing:
        op.drop_table("customer_payment_receipts")
    if "founder_withdrawals" in existing:
        op.drop_table("founder_withdrawals")
    if "founder_contributions" in existing:
        op.drop_table("founder_contributions")
    if "founder_settlements" in existing:
        op.drop_table("founder_settlements")

    if "orders" in existing and not _is_sqlite():
        inspector = sa.inspect(op.get_bind())
        fk_names = {fk["name"] for fk in inspector.get_foreign_keys("orders")}
        if "fk_orders_invoice_id" in fk_names:
            op.drop_constraint("fk_orders_invoice_id", "orders", type_="foreignkey")

    if "invoices" in existing:
        op.drop_table("invoices")
    if "order_items" in existing:
        op.drop_table("order_items")
    if "orders" in existing:
        op.drop_table("orders")
    if "quotation_items" in existing:
        op.drop_table("quotation_items")
    if "quotations" in existing:
        op.drop_table("quotations")
    if "business_settings" in existing:
        op.drop_table("business_settings")
    if "clients" in existing:
        op.drop_table("clients")
    if "slicing_jobs" in existing:
        op.drop_table("slicing_jobs")
    if "cad_models" in existing:
        op.drop_table("cad_models")
