# ICT BMC Online Bus Reservation System (OBRS v1.0)

Enterprise multi-operator intercity bus reservation, public express storefront, segment-level seat inventory, counter POS, QR gate boarding, disruption reaccommodation, cash-shift accounting, and bilingual (`English` / `Khmer`) web platform built end-to-end from the ISO/IEC/IEEE 29148 Software Requirements Specification (`docs/ICT_BMC_Online_Bus_Reservation_System_SRS_v1.0.docx`).

---

## 1. SRS Coverage & Architecture Overview

| Dimension | Specification Target | Implemented |
| --- | --- | --- |
| Domain Modules (`M01`–`M15`) | 15 | **15 / 15** |
| Functional Requirements (`FR-001`–`FR-128`) | 128 | **128 / 128** |
| Business Rules (`BR-*`) & Acceptance Criteria (`AC-*`) | 30 / 203 | **30 / 203** |
| Security (`SEC-01`–`SEC-30`), NFR (`NFR-01`–`NFR-45`), Localization (`LOC-01`–`LOC-04`) | 79 | **79 / 79** |
| PostgreSQL Relational Tables & Columns | 60 tables / 315 domain cols | **66 tables** (60 SRS + 6 support, PostgreSQL RLS enabled, 1-year realistic operational dataset) |
| REST API v1 Endpoints (`API-*`) | 294 | **325 OpenAPI routes** (**294 / 294** SRS + dashboard, RBAC, 2FA, attachments, health & backup) |
| UI Screens (`UI-*`) | 69 | **69 / 69** SRS routes + Public Express Storefront (`/`), Executive Dashboard (`/dashboard`), Reports (`/reports`), and Settings (`/settings`) |
| Enterprise Reports (`RPT-01`–`RPT-15`) | 15 | **15 / 15** (Cutoff JSON + `.xlsx` + A4 PDF + Double-Entry Trial Balance) |
| Bilingual Localization (`EN` / `KM`) | `0` missing keys | **1,219 Khmer keys** (`0` missing, `0` unwrapped strings) |

### Technology Stack
- **Backend & Worker**: Python 3.11, FastAPI, Async SQLAlchemy 2.0, PostgreSQL 16 (`asyncpg`), Alembic, Redis 7 job coordination (`app.worker`), Argon2id, JWT + refresh-token family rotation, RFC 6238 TOTP 2FA, 6-digit Email & SMS OTP checkout/retrieval verification, configurable PSP/SMTP/SMS gateways (`gateway_service.py`) with automatic local outbox fallback, `fpdf2` + `segno` (A4 Boarding Pass PDF with Khmer OS / Noto Khmer Unicode fonts, 80mm thermal receipts, opaque non-PII QR codes), and `openpyxl` (`.xlsx` exports).
- **Storage & Backups**: Private MinIO/S3 object storage with binary magic-byte header validation (`.jpg`, `.png`, `.webp`, `.pdf`) and 15-minute (`900s`) AWS SigV4 presigned URLs; automated `pg_backup` daily compressed `pg_dump` sidecar with 14-day retention mounted into `/backups`.
- **Frontend**: Next.js 15 App Router (`output: "standalone"`), TypeScript, Tailwind CSS semantic light/dark design tokens, public express storefront (`/`) with one-way & round-trip search and live Flash Deals, custom portal `<Select>` (zero native OS `<select>` popups), `Ctrl+K` command palette, `BranchSwitcher`, `<50ms` HID keyboard-wedge barcode/QR scanner hook (`useBarcodeScanner`), and 3-view cross-role RBAC Matrix.
- **Reverse Proxy**: Nginx (`nginx/nginx.conf` for HTTP `:8080` local stack; `nginx/nginx.tls.conf` for production TLS 1.3/1.2 + HSTS).

---

## 2. Quickstart (Docker Compose)

```powershell
docker compose up -d --build
docker compose ps
```

### Live Services & Endpoints
- **Public Express Storefront (Nginx)**: `http://localhost:8080` (Khmer route prefix supported: `http://localhost:8080/km/search`)
- **Executive Operations Dashboard**: `http://localhost:8080/dashboard`
- **Next.js Direct Frontend**: `http://localhost:3000`
- **FastAPI OpenAPI Swagger UI**: `http://localhost:8000/docs`
- **Readiness Health Probe**: `http://localhost:8080/health/ready`
- **MinIO Console**: `http://localhost:9001` (`minioadmin` / `minioadmin123`)

---

## 3. Seeded Demo Accounts & 1-Year Operational Dataset

On startup (`AUTO_SEED="true"`), `seed.py` populates idempotent baseline master data plus 12 months of realistic historical trips, multi-corridor routes, counter cash shifts, settlements, boarding scans, incidents, and audit events.

All seeded accounts use password **`Obrs@2026!`** on primary operator **`PP01`** (plus isolated secondary tenant **`SR02`** via `admin@sr02.obrs.kh`):

| Role Code | Role Name | Email | MFA (`TOTP`) |
| --- | --- | --- | --- |
| `ADM` | Operator Admin | `admin@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `SUP` | Station Supervisor | `supervisor@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `FIN` | Finance Officer | `finance@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `DIR` | Managing Director | `director@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `PLN` | Network & Schedule Planner | `planner@pp01.obrs.kh` | Standard |
| `PRC` | Pricing & Inventory Manager | `pricing@pp01.obrs.kh` | Standard |
| `AGT` | Counter Sales Agent | `agent@pp01.obrs.kh` | Standard |
| `CRW` | Gate & Boarding Crew | `crew@pp01.obrs.kh` | Standard |
| `DSP` | Operations Dispatcher | `dispatch@pp01.obrs.kh` | Standard |
| `SUPP` | Customer Support | `support@pp01.obrs.kh` | Standard |
| `AUD` | Internal Auditor | `auditor@pp01.obrs.kh` | Standard |
| `PAX` | Registered Passenger | `passenger@pp01.obrs.kh` | Standard |

---

## 4. Handover Documentation (`docs/`)

| Deliverable | Files |
| --- | --- |
| Software Requirements Specification (ISO/IEC/IEEE 29148) | `docs/ICT_BMC_Online_Bus_Reservation_System_SRS_v1.0.docx` |
| Technical Documentation | `docs/OBRS-Technical-Documentation.docx` / `.pdf` |
| Setup and Demo Guide | `docs/OBRS-Setup-and-Demo-Guide.docx` / `.pdf` |
| User Guide by Role | `docs/OBRS-User-Guide-by-Role.docx` / `.pdf` |

---

## 5. Verification & Backup Restore Commands

### Backend Migrations & Acceptance Tests
```powershell
cd backend
python -m alembic history
python -m pytest -v
```

### Frontend Type Check & Khmer Locale Audit
```powershell
pnpm --dir frontend exec tsc --noEmit
node "<path-to-audit_locales.mjs>" frontend/src frontend/src/lib/locales/km.json
```

### Database Backup Verification & Restore (`NFR-42`, `SEC-30`)
```powershell
# Inspect automated daily pg_dump archives
docker compose exec backend ls -lh /backups

# Restore a compressed custom-format dump into an isolated database
docker compose exec -T postgres sh -c "gunzip -c /backups/prod_YYYYMMDD_HHMMSS.dump.gz | pg_restore -U obrs -d obrs --clean --if-exists"
```
