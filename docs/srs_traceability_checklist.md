# ICT BMC Online Bus Reservation System (OBRS) — SRS v1.0 Traceability Checklist

Extracted from `docs/ICT_BMC_Online_Bus_Reservation_System_SRS_v1.0.docx` (`docs/srs_extracted.md` & `docs/srs_registry.json`).

## 1. Scope & Registry Totals (Verified 100% Match with Appendix N.1)
- **Modules**: 15 (`M01` – `M15`: `IAM`, `NET`, `FLT`, `SCH`, `FAR`, `INV`, `CUS`, `BKG`, `PAY`, `TKT`, `CHG`, `BRD`, `OPS`, `FIN`, `AUD`)
- **Functional Requirements**: 128 mandatory (`FR-001` – `FR-128`)
- **Business Rules**: 30 (`BR-IAM-01` – `BR-AUD-02`)
- **Non-Functional Requirements**: 45 (`NFR-01` – `NFR-45`)
- **Security Requirements**: 30 (`SEC-01` – `SEC-30`) + Attachment magic-byte & 15-min SigV4 presigned URLs
- **Localization**: 4 (`LOC-01` – `LOC-04`: English `en` & Khmer `km`, `USD` & `KHR`, `Asia/Phnom_Penh`)
- **Database Schema**: 60 SRS tables (315 domain columns + standard `master` / `doc` / `ledger` columns + Appendix H status constraints) + operational support tables (`document_sequences`, `idempotency_records`, `guest_challenges`, `role_permissions`, `attachments`, `notifications`)
- **API Endpoints**: 294 SRS endpoints across 61 resources (`API-IAM-001` – `API-AUD-018`) + executive dashboard, RBAC matrix, 2FA, attachments, reports PDF/Excel, journal trial balance, and `/api/v1/system/health` + `/api/v1/system/backup/export`
- **RBAC Roles & Permissions**: 12 roles (`ADM`, `PLAN`, `PRICE`, `DISP`, `CARE`, `AGENT`, `FIN`, `CREW`, `AUD`, `PAX`, `SYS`, `SUP`) × 15 modules + 173 resource permission codes
- **UI Screens**: 69 SRS routes (`UI-IAM-01`..`UI-AUD-04`, passenger journey `/search`, `/seats`, `/checkout/quote`, `/checkout/pay`, `/my-trips`, `/my-trips/change`, `/account`, `/ticket`, `/login`) + Executive Dashboard (`/`), Unified Reports & Double-Entry Journal (`/reports`), and Enterprise Settings & 3-View RBAC Matrix (`/settings`)
- **Reports & Accounting**: 15 reports (`RPT-01` – `RPT-15`) with cutoff reproducibility, A4 PDF, `.xlsx` Excel, and balanced double-entry journal (`100`, `230`, `240`, `410`)
- **Acceptance Criteria**: 203 (`AC-001` – `AC-128`, `AC-NFR-01` – `AC-NFR-45`, `AC-SEC-01` – `AC-SEC-30`)
