"""Backup and reset service for accounting and founder transaction tables."""
from __future__ import annotations

import gzip
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.logging import logger

# Ordered child-to-parent so DELETE works cleanly even with FK RESTRICT constraints.
TRANSACTION_TABLES: tuple[str, ...] = (
    "shared_event_entries",
    "shared_events",
    "direct_expenses",
    "founder_personal_expenses",
    "founder_profit_shares",
    "profit_distribution_runs",
    "founder_settlements",
    "founder_contributions",
    "founder_withdrawals",
    "customer_payment_receipts",
    "journal_entry_lines",
    "journal_entries",
)

BACKUP_FILENAME_RE = re.compile(r"^visioncraft_tx_backup_\d{8}_\d{6}_[a-f0-9]{6}\.json\.gz$")


def get_backup_dir() -> Path:
    backup_dir = Path(settings.STORAGE_LOCAL_ROOT) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return str(value)


async def _fetch_table_rows(db: AsyncSession, table_name: str) -> list[dict[str, Any]]:
    result = await db.execute(text(f'SELECT * FROM "{table_name}"'))
    rows = result.mappings().all()
    return [dict(row) for row in rows]


async def create_transaction_backup(
    db: AsyncSession,
    *,
    requested_by_id: str | None,
    requested_by_name: str | None,
    include_orders: bool = True,
) -> tuple[Path, dict[str, int]]:
    """
    Create a compressed JSON snapshot of all transaction tables (plus account balances
    and optionally orders) before resetting. Verifies the file is written and non-empty.
    """
    now = datetime.now(timezone.utc)
    backup_dir = get_backup_dir()
    filename = f"visioncraft_tx_backup_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.json.gz"
    backup_path = backup_dir / filename

    dialect_name = db.bind.dialect.name if db.bind is not None else "unknown"
    tables_data: dict[str, list[dict[str, Any]]] = {}
    row_counts: dict[str, int] = {}

    for table in TRANSACTION_TABLES:
        rows = await _fetch_table_rows(db, table)
        tables_data[table] = rows
        row_counts[table] = len(rows)

    # Always snapshot accounts (to preserve pre-reset cached balances)
    tables_data["accounts"] = await _fetch_table_rows(db, "accounts")
    if include_orders:
        tables_data["orders"] = await _fetch_table_rows(db, "orders")

    payload = {
        "schema_version": 1,
        "backup_type": "transactions_pre_reset",
        "created_at": now.isoformat(),
        "requested_by_id": requested_by_id,
        "requested_by_name": requested_by_name,
        "dialect": dialect_name,
        "row_counts": row_counts,
        "tables": tables_data,
    }

    encoded = json.dumps(payload, default=_json_default, ensure_ascii=False).encode("utf-8")
    with gzip.open(backup_path, "wb") as fh:
        fh.write(encoded)

    if not backup_path.exists() or backup_path.stat().st_size == 0:
        raise RuntimeError("Backup verification failed: output file is missing or empty.")

    logger.info(
        "Created transaction backup %s (%d bytes, %d tx rows) by %s",
        filename,
        backup_path.stat().st_size,
        sum(row_counts.values()),
        requested_by_name or requested_by_id or "unknown",
    )
    return backup_path, row_counts


async def backup_and_reset_transactions(
    db: AsyncSession,
    *,
    requested_by_id: str | None,
    requested_by_name: str | None,
    reset_order_payments: bool = True,
) -> dict[str, Any]:
    """
    Back up all transaction data first, then clear all transactions, zero account
    balances, restart shared_events_seq (on PostgreSQL), and optionally reset order
    payment statuses to UNPAID.
    """
    backup_path, row_counts = await create_transaction_backup(
        db,
        requested_by_id=requested_by_id,
        requested_by_name=requested_by_name,
        include_orders=reset_order_payments,
    )

    dialect_name = db.bind.dialect.name if db.bind is not None else "unknown"

    try:
        if dialect_name == "postgresql":
            table_list = ", ".join(f'"{t}"' for t in TRANSACTION_TABLES)
            await db.execute(text(f"TRUNCATE TABLE {table_list}"))
            await db.execute(text("ALTER SEQUENCE shared_events_seq RESTART WITH 1"))
        else:
            for table in TRANSACTION_TABLES:
                await db.execute(text(f'DELETE FROM "{table}"'))

        await db.execute(text("UPDATE accounts SET current_balance = 0.00"))

        orders_reset_count = 0
        if reset_order_payments:
            count_res = await db.execute(
                text(
                    "SELECT COUNT(*) FROM orders "
                    "WHERE payment_status != 'UNPAID' OR paid_amount_lkr != 0"
                )
            )
            orders_reset_count = int(count_res.scalar() or 0)
            await db.execute(
                text(
                    "UPDATE orders SET "
                    "payment_status = 'UNPAID', "
                    "paid_amount_lkr = 0.00, "
                    "payment_method = NULL, "
                    "payment_collected_by = NULL, "
                    "paid_at = NULL"
                )
            )

        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Transaction reset failed after backup %s was saved.", backup_path.name)
        raise

    total_cleared = sum(row_counts.values())
    now = datetime.now(timezone.utc)
    return {
        "backup_filename": backup_path.name,
        "backup_size_bytes": backup_path.stat().st_size,
        "total_rows_cleared": total_cleared,
        "cleared_tables": row_counts,
        "orders_payment_reset": orders_reset_count,
        "reset_at": now,
        "message": (
            f"Backup saved ({backup_path.name}). "
            f"Cleared {total_cleared} transaction record(s) and reset account balances to 0.00."
        ),
    }


def list_transaction_backups() -> list[dict[str, Any]]:
    backup_dir = get_backup_dir()
    items: list[dict[str, Any]] = []
    for path in sorted(backup_dir.glob("visioncraft_tx_backup_*.json.gz"), reverse=True):
        if not path.is_file() or not BACKUP_FILENAME_RE.match(path.name):
            continue
        stat = path.stat()
        items.append(
            {
                "filename": path.name,
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            }
        )
    return items


def resolve_backup_file(filename: str) -> Path | None:
    if not BACKUP_FILENAME_RE.match(filename):
        return None
    backup_dir = get_backup_dir().resolve()
    candidate = (backup_dir / filename).resolve()
    if candidate.parent != backup_dir or not candidate.is_file():
        return None
    return candidate
