# ICT BMC Online Bus Reservation System (OBRS v1.0)

Enterprise multi-operator intercity bus reservation platform physically separated into two standalone Next.js 15 applications — a public **Passenger Web App** (`frontend-web/`) and an internal **Operator & Staff Admin Console** (`frontend-admin/`) — sharing a unified FastAPI + PostgreSQL 16 + Redis 7 + MinIO S3 backend.

---

## 1. Separated Production Architecture

| Application | Directory | Direct Port | Nginx Proxy | Target Users & Scope |
| --- | --- | --- | --- | --- |
| **Passenger Web App** | `frontend-web/` | `:3000` | `http://localhost:8080` (`obrs.example.kh`) | Public travelers & registered passengers (`/`, `/search`, `/seats`, `/checkout/*`, `/ticket`, `/my-trips/*`, `/account`, `/login`). Powered live by Admin-linked `/api/v1/public/storefront` (Flash Deals, Trending Places, Route Directories & support contacts), `PassengerShell`, 5-step booking funnel bar, 6-digit Email/SMS OTP verification, SVG country flag dropdown (`en` / `km` / `zh`), page-refresh shimmer skeletons, `17.5px` base typography, and **zero** staff/admin bundles. |
| **Passenger Mobile App** | `frontend-mobile/` | Android / iOS | uses `:8080` | Flutter version of the passenger website, for customers only: search, seats, payment, QR tickets that open offline, change or cancel, and account, in `en` / `km` / `zh`. See `frontend-mobile/README.md`. |
| **Operator Admin Console** | `frontend-admin/` | `:3001` | `http://localhost:8081` (`ops.obrs.example.kh`) | Authorized operator staff across 11 staff roles (`/login` with TOTP 2FA, GMS-style `/dashboard` with `TODAY \| 7D \| MTD \| YTD` Recharts Trend/Donut charts, all 60 `/ops/[resource]` workspaces, `/reports` + Double-Entry Journal, `/settings` + 3-View RBAC Matrix, `/account`). Enforces strict staff-only auth guard, `PanelLeft` collapsible sticky `100vh` sidebar with bottom User Identity/Role card, SVG country flag dropdown (`en` / `km` / `zh`), shimmer skeletons, and `17.5px` base typography. |
| **Unified Backend & Worker** | `backend/` | `:8000` | `/api/v1/*`, `/health/*` | FastAPI modular monolith (327 OpenAPI operations across 250 paths, 173 RBAC permissions, 66 PostgreSQL RLS tables, `app.worker` hold-expiry & outbox sweeper, trilingual `EN`/`KM`/`ZH` Unicode PDF/QR/Excel generators). |

---

## 2. Quickstart (Docker Compose — 9-Service Stack)

```powershell
docker compose up -d --build
docker compose ps
```

### Live Endpoints
- **Passenger Web App (Nginx)**: `http://localhost:8080` (Locale route prefixes: `/en/*`, `/km/*`, `/zh/*`, e.g. `http://localhost:8080/zh/search`)
- **Operator & Staff Admin Console (Nginx)**: `http://localhost:8081` (Locale route prefixes: `/en/*`, `/km/*`, `/zh/*`)
- **Passenger Web Direct (Next.js)**: `http://localhost:3000`
- **Operator Admin Direct (Next.js)**: `http://localhost:3001`
- **FastAPI OpenAPI Swagger UI**: `http://localhost:8000/docs`
- **Readiness Health Probe**: `http://localhost:8080/health/ready`
- **MinIO Console**: `http://localhost:9001` (`minioadmin` / `minioadmin123`)

### Local Development (Without Docker)
```powershell
# 1. Backend API (:8000)
cd backend
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 2. Passenger Web App (:3000)
pnpm --dir frontend-web install
pnpm --dir frontend-web dev

# 3. Operator Admin Console (:3001)
pnpm --dir frontend-admin install
pnpm --dir frontend-admin dev
```

### Production
`docker-compose.prod.yml` runs the same services with your own secrets, HTTPS, no demo data, and only nginx open to
the outside. It is a separate installation (`obrs-prod`) and never touches the data of the demo.

1. Copy `.env.production.example` to `.env.production` and fill in every value.
2. Put `fullchain.pem` and `privkey.pem`, valid for both addresses, in `nginx/certs/`.
3. Start it, then create your company and its first administrator. The password is shown once.

```powershell
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
```powershell
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml exec backend python -m app.create_operator --name "Your Company" --email you@example.com --full-name "Your Name"
```

The administrator signs in, changes the password and turns on 2FA under **My Account**. The passenger site shows
the first company you create.
Copy the backup volume (`obrs-prod_pg_backups`) to another machine regularly.

---

## 3. Seeded Accounts & 1-Year Operational Dataset

On startup (`AUTO_SEED="true"`), `seed.py` populates idempotent master data plus 12 months of realistic historical trips, multi-corridor routes, counter cash shifts, settlements, boarding scans, incidents, and audit events.

All seeded accounts use password **`Obrs@2026!`** on primary operator **`PP01`** (plus isolated secondary tenant **`SR02`** via `admin@sr02.obrs.kh`):

### Operator Admin Console Accounts (`http://localhost:8081/login`)
| Role Code | Role Name | Email | MFA (`TOTP`) |
| --- | --- | --- | --- |
| `SYS` | Operations Director | `director@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `ADM` | Operator Administrator | `admin@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `SUP` | Station Supervisor | `supervisor@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `FIN` | Finance Officer | `finance@pp01.obrs.kh` | Enabled (`JBSWY3DPEHPK3PXP`) |
| `PLAN` | Service Planner | `planner@pp01.obrs.kh` | Standard |
| `PRICE` | Pricing Manager | `pricing@pp01.obrs.kh` | Standard |
| `AGENT` | Counter Sales Agent | `agent@pp01.obrs.kh` | Standard |
| `CREW` | Boarding Crew | `crew@pp01.obrs.kh` | Standard |
| `DISP` | Operations Dispatcher | `dispatch@pp01.obrs.kh` | Standard |
| `CARE` | Customer Support | `support@pp01.obrs.kh` | Standard |
| `AUD` | Internal Auditor | `auditor@pp01.obrs.kh` | Standard |

### Passenger Web App Account (`http://localhost:8080/login`)
| Role Code | Role Name | Email | Portal |
| --- | --- | --- | --- |
| `PAX` | Registered Passenger (Sok Dara) | `passenger@pp01.obrs.kh` | Passenger Web App (`:8080` / `:3000`) |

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

What has been checked against the SRS, and what is still open, is listed in `docs/srs_traceability_checklist.md`.

### Payments and Messages Without a Provider
With `PSP_GATEWAY_URL` empty, checkout completes through a sandbox endpoint (`POST /api/v1/payment-intents/{id}/sandbox-pay`)
and messages are recorded as `simulated`. With `ENVIRONMENT=production` the sandbox endpoint is off, a missing message
gateway is recorded as `failed`, and the backend refuses to start with the default secrets.

### Frontend Type Checks & Trilingual Locale Audits (`EN` / `KM` / `ZH`)
```powershell
pnpm --dir frontend-web exec tsc --noEmit
pnpm --dir frontend-admin exec tsc --noEmit
node "<path-to-audit_locales.mjs>" frontend-web/src frontend-web/src/lib/locales/km.json
node "<path-to-audit_locales.mjs>" frontend-web/src frontend-web/src/lib/locales/zh.json
node "<path-to-audit_locales.mjs>" frontend-admin/src frontend-admin/src/lib/locales/km.json
node "<path-to-audit_locales.mjs>" frontend-admin/src frontend-admin/src/lib/locales/zh.json
```

### Database Backup Verification & Restore
```powershell
docker compose exec backend ls -lh /backups
docker compose exec -T postgres sh -c "gunzip -c /backups/prod_YYYYMMDD_HHMMSS.dump.gz | pg_restore -U obrs -d obrs --clean --if-exists"
```
