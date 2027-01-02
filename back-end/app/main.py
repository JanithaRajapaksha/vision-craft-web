"""Vision Craft OS Backend Main FastAPI Application."""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import settings
from app.core.logging import setup_logging, logger
from app.core.exceptions import DomainException
from app.modules.accounting.ledger_service import LinkedEventReversalError
from app.modules.founders.posting_service import EventConflictError
from app.modules.auth.router import router as auth_router
from app.modules.accounting.router import router as accounting_router
from app.modules.founders.router import router as founders_router
from app.modules.printing_3d.router import router as printing_3d_router
from app.modules.commercial.router import router as commercial_router
from app.modules.pcb.router import router as pcb_router
from app.modules.system.router import router as system_router
from app.modules.system.middleware import ResourceProfilingMiddleware
from app.core.database import engine, Base
import app.modules.printing_3d.models
import app.modules.commercial.models
import app.modules.founders.models

# Setup structured logging
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure database tables exist (e.g. PostgreSQL in Docker or SQLite in dev)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # Lightweight schema self-healing for new columns on existing tables
        def _migrate_columns(sync_conn):
            from sqlalchemy import inspect, text
            inspector = inspect(sync_conn)
            if "orders" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("orders")]
                if "order_type" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN order_type VARCHAR(50) DEFAULT '3D_PRINTING'"))
                if "payment_status" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN payment_status VARCHAR(30) DEFAULT 'UNPAID'"))
                if "paid_amount_lkr" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN paid_amount_lkr NUMERIC(15, 2) DEFAULT 0.00"))
                if "payment_method" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN payment_method VARCHAR(100)"))
                if "payment_collected_by" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN payment_collected_by VARCHAR(100)"))
                if "paid_at" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN paid_at TIMESTAMP"))
                if "estimated_amount_lkr" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN estimated_amount_lkr NUMERIC(15, 2) DEFAULT 0.00"))
                if "final_amount_lkr" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN final_amount_lkr NUMERIC(15, 2)"))
                if "price_revision_notes" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN price_revision_notes TEXT"))
                if "price_revisions" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN price_revisions JSON DEFAULT '[]'"))
                if "technical_details" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN technical_details JSON DEFAULT '{}'"))
                if "approved_by_partner" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN approved_by_partner VARCHAR(100)"))
                if "invoice_id" not in cols:
                    sync_conn.execute(text("ALTER TABLE orders ADD COLUMN invoice_id VARCHAR(36)"))
            if "users" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("users")]
                if "phone" not in cols:
                    sync_conn.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(50)"))
            if "quotations" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("quotations")]
                if "estimated_amount_lkr" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN estimated_amount_lkr NUMERIC(15, 2) DEFAULT 0.00"))
                if "final_amount_lkr" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN final_amount_lkr NUMERIC(15, 2)"))
                if "price_revision_notes" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN price_revision_notes TEXT"))
                if "price_revisions" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN price_revisions JSON DEFAULT '[]'"))
                if "technical_details" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN technical_details JSON DEFAULT '{}'"))
                if "approved_by_partner" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN approved_by_partner VARCHAR(100)"))
                if "estimate_notice" not in cols:
                    sync_conn.execute(text("ALTER TABLE quotations ADD COLUMN estimate_notice TEXT DEFAULT 'Notice: This quotation is an initial estimate. The final price may change after engineering review.'"))
            if "invoices" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("invoices")]
                if "order_id" not in cols:
                    sync_conn.execute(text("ALTER TABLE invoices ADD COLUMN order_id VARCHAR(36)"))
        await conn.run_sync(_migrate_columns)
    try:
        from app.seed import seed_database
        await seed_database()
    except Exception as e:
        logger.warning(f"Database auto-seed notice: {e}")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Vision Craft OS – Complete Business Management System for Engineering & FDM Manufacturing Operations",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# CORS Middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Real-time resource profiling and telemetry middleware
app.add_middleware(ResourceProfilingMiddleware)


@app.exception_handler(EventConflictError)
@app.exception_handler(LinkedEventReversalError)
async def conflict_exception_handler(request: Request, exc: DomainException):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(DomainException)
async def domain_exception_handler(request: Request, exc: DomainException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": exc.message, "code": exc.code},
    )


# Health check endpoint
@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "demo_mode": settings.is_demo_mode,
        "app_name": settings.APP_NAME,
        "currency": settings.DEFAULT_CURRENCY,
    }


@app.get("/api/v1/config", tags=["Configuration"])
async def get_public_config():
    """Expose non-sensitive runtime environment & feature flags."""
    demo = settings.is_demo_mode
    return {
        "environment": settings.ENVIRONMENT,
        "app_name": settings.APP_NAME,
        "company_name": settings.COMPANY_NAME,
        "currency": settings.DEFAULT_CURRENCY,
        "demo_mode": demo,
        "features": {
            "demo_login": demo,
            "sample_3d_model": demo,
            "sample_pcb_board": demo,
            "dev_shortcuts": demo,
        },
    }


# Include modular domain routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(accounting_router, prefix="/api/v1")
app.include_router(founders_router, prefix="/api/v1")
app.include_router(printing_3d_router, prefix="/api/v1")
app.include_router(commercial_router, prefix="/api/v1")
app.include_router(pcb_router, prefix="/api/v1")
app.include_router(system_router, prefix="/api/v1")

