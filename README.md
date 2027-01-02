# Vision Craft OS – Complete Business Management System

A production-grade, modular business management platform and centralized operating system built for **Vision Craft** engineering and manufacturing operations (FDM 3D printing, PCB design, PCB fabrication & assembly, electronics prototyping, and custom engineering projects). Operated by 4 co-founders (Janitha, Lalitha, Thakshila, Melanka) with accounting in Sri Lankan Rupees (LKR).

---

## 1. System Features

- **Executive & Financial Dashboard:** Real-time revenue, expenses, net profit, accounts receivable aging, production job queues, inventory alerts, and founder capital balances.
- **3D Printing Management:**
  - CAD model ingestion (`.stl`, `.3mf`, `.obj`) with WebGL 3D preview.
  - Multi-printer hardware and nozzle profile management.
  - Asynchronous slicing execution via **PrusaSlicer** / **OrcaSlicer** headless CLI.
  - Automated telemetry extraction (filament mass in grams, print duration in seconds, layer counts).
  - Configurable multi-factor price estimation engine (filament cost, machine hourly depreciation, electricity tariffs, technician labor, risk contingency factor, target margins, and minimum order floors).
- **PCB & Engineering Services:**
  - Technical specification builder for PCB design, fabrication, assembly (SMT/THT pin counts, copper weight, layer counts).
  - Configurable hourly rates, fixed-price services, and custom quotation items.
- **Customer CRM:** Comprehensive customer directory (individual & business), previous quotes, invoices, payment history, and credit limit tracking.
- **Quotation & Revision Engine:** Multi-service quotations, sequential numbering (`QT-2026-0001`), versioned revisions, professional PDF generation, and one-click conversion to projects.
- **Project & Job Tracking:** Project management (`PRJ-2026-0001`) with production jobs (`JOB-2026-0001`), technician time logs, material consumption records, and QA sign-off.
- **Invoicing & Payments:** Sequential invoicing (`INV-2026-0001`), advance deposit handling, partial payments, payment receipts (`REC-2026-0001`), and Accounts Receivable aging.
- **Dual Inventory Management:**
  - 3D Printing: Filaments (by brand, type, color, weight), resins, nozzles, spare parts.
  - Electronics: ICs, microcontrollers, passive components, connectors, PCB blanks.
  - Weighted average cost valuation, stock movements, and automatic consumption journal postings.
- **Double-Entry Accounting Ledger:**
  - Standard Chart of Accounts (Assets, Liabilities, Equity, Revenue, COGS, OPEX).
  - Strict balance enforcement ($\sum \text{Debit} = \sum \text{Credit}$).
  - Immutable journal entries (strict prohibition of silent edits; compensatory reversal entries only).
  - Fixed asset register and automated monthly depreciation schedules.
  - Financial statements: Profit & Loss (P&L), Balance Sheet, Cash Flow, Trial Balance.
- **Four-Founder Financial Management:**
  - Independent tracking of Legal Equity Ownership vs. Profit-Sharing Ratios.
  - Founder Capital Accounts (Equity).
  - Founder Personal Out-of-Pocket Expense Claims & Tax-Free Reimbursements (Liabilities).
  - Liquidity-gated, reserve-protected profit distribution runs with 4-way multi-signature approval.
- **Role-Based Access Control (RBAC):** Super Admin, Founder, Accountant, Technician, Employee with complete audit logging.

---

## 2. Technology Stack

| Tier | Technologies |
| :--- | :--- |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, Lucide Icons, Recharts, Three.js |
| **Backend** | Python 3.10+, FastAPI, SQLAlchemy 2.0 (Async), Pydantic v2, Alembic |
| **Database** | PostgreSQL 16+ (Strict ACID, NUMERIC 15,2 precision) |
| **Background Jobs** | Redis, Celery (Slicing workers, PDF rendering, Depreciation beat) |
| **Storage** | Pluggable Storage Abstraction (Local Disk for dev $\rightarrow$ AWS S3 / MinIO for prod) |
| **Slicer Engine** | PrusaSlicer & OrcaSlicer Headless CLI |
| **Testing** | Pytest (Backend API, Ledger rules, Cost engine) |

---

## 3. Architecture Documentation

Detailed architectural blueprints are available in the repository:
- [System Architecture Specification](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Database Schema & Entity Relationship Design](docs/architecture/DATABASE_SCHEMA.md)
- [Double-Entry Accounting & Four-Founder Rules](docs/architecture/ACCOUNTING_AND_FOUNDER_RULES.md)
- [3D Slicer Integration & Cost Estimation Math](docs/architecture/SLICER_INTEGRATION_AND_ESTIMATION.md)

---

## 4. Getting Started (Development Setup)

### Prerequisites
- Python 3.10+
- Node.js 20+ LTS & npm
- PostgreSQL 14+
- Redis Server
- PrusaSlicer / OrcaSlicer (Optional for headless local slicing)

### Backend Setup
```bash
cd back-end
uv sync
cp ../.env.example .env
# Edit .env with your local PostgreSQL and Redis credentials
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

### Celery Background Worker Setup
```bash
cd back-end
uv run celery -A app.tasks.celery_app worker --loglevel=info -Q slicing,pdf,default
```

### Frontend Setup
```bash
cd front-end
npm install
npm run dev
# Open http://localhost:3000 in your browser
```

### Hybrid Local Run (Postgres & OrcaSlicer in Docker, Backend & Frontend Native)
Run everything with a single command:
```bash
./scripts/dev.sh
# Optional flags: --with-redis  --build  --stop-docker
```
Or start each service manually:
```bash
# 1. Start Docker services (add `redis` if you need Celery background tasks)
docker compose up -d postgres orca_slicer

# 2. Start backend locally (ensure back-end/.env uses localhost:5432 and http://localhost:8091)
cd back-end
uv run uvicorn app.main:app --reload --port 8000

# 3. Start frontend locally (in another terminal)
cd front-end
npm run dev
```
- `DATABASE_URL=postgresql+asyncpg://visioncraft_admin:visioncraft_secure_pass@localhost:5432/visioncraft_db`
- `ORCA_API_URL=http://localhost:8091`

### Full Stack (Docker Compose)
```bash
docker compose up -d --build
# Rebuild a single service after changes (e.g., frontend):
docker compose up -d --build frontend
```

---

## 5. Founder Accounts & Password Management

The login screen (`/login`) accepts either a **username** or an **email address** (case-insensitive).

- Logged-in users can change their own password at **Profile → Password & Security** (`/account`) via `POST /api/v1/auth/change-password`.
- Founders/admins can reset another user's password from `/account` via `POST /api/v1/auth/reset-password`.

### CLI Commands (Local)
Run from `back-end/`:
```bash
# List founder & admin accounts
PYTHONPATH=. .venv/bin/python scripts/manage_founders.py list

# Update the 4 founder accounts to their configured usernames & initial passwords
PYTHONPATH=. .venv/bin/python scripts/manage_founders.py apply-defaults

# Reset any user's password if locked out
PYTHONPATH=. .venv/bin/python scripts/manage_founders.py reset-password JanithaR NewPass123
```

### CLI Commands (Deployed VM / Docker)
```bash
# List founder & admin accounts
docker exec visioncraft_backend uv run --no-sync python scripts/manage_founders.py list

# Update the 4 founder accounts in the VM database
docker exec visioncraft_backend uv run --no-sync python scripts/manage_founders.py apply-defaults

# Reset any user's password in the VM database
docker exec visioncraft_backend uv run --no-sync python scripts/manage_founders.py reset-password JanithaR NewPass123
```

---

## 6. Database Backup & Restore

```bash
# Create a backup (custom format for full restore)
mkdir -p backups
docker exec visioncraft_postgres pg_dump \
  -U visioncraft_admin \
  -d visioncraft_db \
  -Fc \
  > backups/visioncraft_db_$(date +%F_%H%M).dump

# Restore from a backup
docker exec -i visioncraft_postgres pg_restore \
  -U visioncraft_admin \
  -d visioncraft_db \
  --clean --if-exists \
  < backups/visioncraft_db_YYYY-MM-DD_HHMM.dump

# Export a table to CSV for viewing in Excel / Sheets
docker exec visioncraft_postgres psql \
  -U visioncraft_admin \
  -d visioncraft_db \
  -c "\copy (SELECT * FROM journal_entries ORDER BY entry_date DESC) TO STDOUT WITH CSV HEADER" \
  > journal_entries_$(date +%F).csv
```

---

## 7. Environment Modes & Demo Mode (`DEMO_MODE`)

Vision Craft Web uses centralized configuration for `development`, `staging`, and `production` environments:

- **Backend config:** `back-end/app/config.py` (`ENVIRONMENT`, `DEMO_MODE`, `settings.is_demo_mode`)
- **Frontend config:** `front-end/src/lib/config.ts` (`NEXT_PUBLIC_APP_ENV`, `NEXT_PUBLIC_DEMO_MODE`, `appConfig`)
- **Dev/Demo-only UI components:** `front-end/src/components/dev/`

| Environment | Default `DEMO_MODE` | Can override? |
|---|---|---|
| `development` | `true` | Yes (`DEMO_MODE=false` / `NEXT_PUBLIC_DEMO_MODE=false`) |
| `staging` | `false` | Yes (`DEMO_MODE=true` / `NEXT_PUBLIC_DEMO_MODE=true`) |
| `production` | `false` | **No** — always forced `false` on both backend and frontend |

### Enabling Demo Mode (Local Development / Staging)
```bash
# Backend (.env)
ENVIRONMENT=development
DEMO_MODE=true

# Frontend (.env or build args)
NEXT_PUBLIC_APP_ENV=development
NEXT_PUBLIC_DEMO_MODE=true
```

### Disabling Demo Mode (Production)
```bash
ENVIRONMENT=production
DEMO_MODE=false
NEXT_PUBLIC_APP_ENV=production
NEXT_PUBLIC_DEMO_MODE=false
```

### What `DEMO_MODE` Controls
- **Frontend UI (hidden & excluded from production behavior):**
  - Quick Co-Founder & Demo Customer login buttons on `/login` (`components/dev/demo-login-panel.tsx`)
  - **Try Sample Model** button on `/3d-printing` (`components/dev/sample-cube-button.tsx`)
  - **Try Sample Board** button on `/pcb-printing` (`components/dev/sample-board-button.tsx`)
- **Backend API (returns `403 Forbidden` when disabled):**
  - `POST /api/v1/3d-printing/sample-cube`
  - `POST /api/v1/pcb/sample-board`
  - `POST /api/v1/system/resources/reset`
- **Public Runtime Config:**
  - `GET /api/v1/config` and `GET /api/v1/health` expose the active `environment` and `demo_mode` state (no secrets).

### Production Print Queue Safety
Even when `DEMO_MODE=true` (such as in local development or staging), sample/test-print jobs are explicitly blocked from entering the real production print queue:
- `sample-cube` slicing jobs are tagged with `status="DEMO_SAMPLE"` and `pricing_breakdown["is_demo"]=true`, and rejected by `POST /api/v1/commercial/orders/from-slice`.
- `Benchmark_50x50mm_SingleLayer` PCB boards are rejected by `POST /api/v1/pcb/order`.

---

## 8. Phased Implementation Roadmap

1. **Phase 1: Foundation, DB, Storage & RBAC**
2. **Phase 2: Accounting Engine & Four-Founder Module**
3. **Phase 3: Inventory Management & Sourcing**
4. **Phase 4: 3D Printing Management & Slicer Integration**
5. **Phase 5: PCB & Engineering Services**
6. **Phase 6: CRM & Quotation Management**
7. **Phase 7: Project & Production Job Management**
8. **Phase 8: Invoicing & Payment Processing**
9. **Phase 9: Dashboards & Financial Reports**
10. **Phase 10: Testing, Hardening & Docker Deployment**

