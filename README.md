# AutoWheel Cloud Web App (`SHANTI MOTORS`)

Cloud-ready web mirror of the **AutoWheel (`StoneMagic.exe`)** Windows application, built with **FastAPI**, **SQLAlchemy**, and a responsive browser UI.

## Features (Phase 1)
- **AutoWheel Login & Role Permissions**: Authenticates users from `tblLogin` (passwords securely converted to PBKDF2-SHA256 during sync) and enforces per-form `tblUserRights` (`bView`) + Financial Year switcher (`tblFinYear` 2019–2027).
- **Live Executive Dashboard**: Vehicle sales, workshop job card pipeline, parts & job billing, chassis in-stock, monthly revenue trends, and Cash/Bank ledger balances.
- **Showroom**: Vehicle Sales Invoices (with printable GST Retail Invoice), Chassis Stock & Movement (`In Stock`, `Sold`, `Workshop`), Enquiries, and Quotations.
- **Workshop**: Job Cards (`Open`, `Issued`, `Ready`, `Billed`, `Closed`) with complaint/labour/issued-parts/bill drill-down, Estimates, and Vehicle Service History search.
- **Parts & Inventory**: 62,000+ Product Catalog with computed current stock (`uspStock` formula), Parts Sale Invoices & Job Bills, and Purchase Bills.
- **Accounts & Ledgers**: Ledger balances (`Dr`/`Cr`), full Account Book Statement (`To`/`By` + running balance), Day Book / Voucher Register, and Party-wise Outstanding.
- **Reports & Module Map**: GSTR-1 B2B & HSN Summary, GST Sale/Purchase totals, Job Register (Oil / Labour / Parts split), Trial Balance by Account Head, and full 174-module AutoWheel directory.

---

## 1. Sync Data from Local SQL Server (`DESKTOP-PB9ND0A\AUTOWHEEL`)

On your office Windows machine:

```powershell
cd d:\Projects\autowheel-web
pip install -r requirements.txt
pip install -r requirements-sync.txt

# Sync into local SQLite (data/autowheel.db):
python sync_from_sqlserver.py

# Or sync directly into a Cloud PostgreSQL database (Render / Neon / Supabase / Railway):
python sync_from_sqlserver.py --target "postgresql://user:password@host:5432/autowheel"
```

You can re-run `sync_from_sqlserver.py` anytime (or schedule it with Windows Task Scheduler) to refresh the cloud database.

---

## 2. Run Locally

```powershell
cd d:\Projects\autowheel-web
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser and sign in with your AutoWheel username and password (e.g., `Admin` or any active user from `tblLogin`).

---

## 3. Deploy to Cloud Hosting

### Option A: Cloud PostgreSQL + Docker / Render / Railway / Fly.io
1. Provision a PostgreSQL database (e.g., Neon, Supabase, or Render Postgres).
2. Run `python sync_from_sqlserver.py --target "postgresql://..."` from your office PC.
3. Deploy this repo using the included `Dockerfile` with environment variables:
   - `DATABASE_URL=postgresql://...`
   - `SECRET_KEY=<long-random-secret>`
   - `COMPANY_ID=1`

### Option B: Render with Persistent Disk (`render.yaml`)
1. Push `d:\Projects\autowheel-web` to GitHub/GitLab and connect it to Render (`render.yaml` is pre-configured).
2. Upload/sync `data/autowheel.db` to `/var/data/autowheel.db` (or point `DATABASE_URL` to Cloud Postgres).
