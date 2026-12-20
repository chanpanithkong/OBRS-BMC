# ICT BMC Online Bus Reservation System (OBRS) — SRS v1.0 Traceability Checklist

Extracted from `docs/ICT_BMC_Online_Bus_Reservation_System_SRS_v1.0.docx` (`docs/srs_extracted.md` & `docs/srs_registry.json`).

## 1. Scope & Registry Totals

These totals show that every table, endpoint, role and screen named in the SRS exists. They do not show that each
requirement behaves as written; Sections 2 to 4 record what has been checked.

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

## 2. Behaviour Review of 15 December 2026

The code was read against the SRS and the gaps below were closed. "Test" names the automated test in `backend/tests`;
"Review" means the change was read and type-checked but has no test of its own.

| Area | What now holds | SRS | Evidence |
| --- | --- | --- | --- |
| Ownership | Passengers and guests reach only their own bookings, holds, payments, tickets and changes | FR-052, FR-060, SEC-03 | `test_guest_purchase_is_private_...` |
| Staff data | Dashboard, reports, RBAC, notifications, attachments and health need a staff session; each report needs the permission its SRS row names | SEC-02, BR-AUD-02 | `test_passengers_cannot_reach_staff_data` |
| Payment evidence | A capture needs the provider's HMAC over the exact body. The shared key itself and staff sessions are refused | FR-071, SEC-12 | `test_guest_purchase_is_private_...` |
| Unusable captures | Late, duplicate, mismatched or over-ceiling captures open a reconciliation case and issue no ticket | FR-038, FR-073, FR-075 | `test_promotion_ceiling_...`, `test_m05_...` (duplicates: Review) |
| Fares | Each traveler pays the fare of their own seat class; a segment with no published fare is not offered | FR-035, FR-041 | `test_guest_purchase_is_private_...`, `test_hold_rules` |
| Exchange | The server sets the difference, and only money captured for that exchange covers it | FR-090, FR-091 | `test_exchange_charges_the_real_fare_difference` |
| Refunds | Approval needs the approve right and MFA; a cash refund leaves an open drawer | FR-004, FR-114 | `test_cash_sale_refund_leaves_the_drawer` |
| Cancelled departure | Every traveler gets a case, and declining keeps the whole fare refundable, also after boarding | FR-104, FR-108, FR-109 | `test_cancelled_departure_gives_a_full_refund_path` |
| Vehicle swap | Displaced travelers are placed first; seat class must match; a swap is refused once boarding has started | FR-106, FR-107 | `test_vehicle_swap_waits_...`, `test_scanner_belongs_...` |
| Boarding | A scanner works only for its assigned crew member, and not on a cancelled trip | FR-097, FR-099 | `test_scanner_belongs_...` |
| Outage entries | Paper entries for another trip or stop become exceptions and board nobody | FR-100 | Review |
| Cash shifts | One open drawer per till and per cashier; a shift is counted once | FR-112, FR-116 | `test_cash_sale_refund_leaves_the_drawer` |
| Messages | The record says `sent` only when a gateway accepted the message, otherwise `simulated` or `failed` | FR-124, FR-125 | `test_worker_reports_real_delivery_...` |
| Operational alerts | Late hold expiry and old unmatched captures notify staff | NFR-35, NFR-36 | `test_worker_reports_real_delivery_...` |
| Imports | Routes, fleet and timetable rows are all validated first, and a replay adds nothing | FR-126, FR-127 | `test_imports_validate_everything_...` |
| Status changes | Only the Appendix H transitions are possible, and generic create and edit routes cannot set status or totals | Appendix H | `test_generic_routes_do_not_bypass_workflows` |
| Passenger cancellation | Cancelling opens one refund request and tells finance | FR-092, FR-093 | `test_passenger_cancellation_opens_one_refund_for_review` |
| Exchange journey | Only the same two stops are offered; a hold on another route is refused | FR-090, FR-091 | `test_exchange_stays_on_the_journey_that_was_sold` |
| Stranded travelers | Staff move or refund a traveler in one step, with the seat and ticket changed together | FR-108 | `test_supervisor_moves_a_stranded_traveler_in_one_step` |
| Round trip | Both legs are one booking and one payment, and expire together | — (added) | `test_round_trip_is_one_booking_and_one_payment` |
| Forgotten password | An emailed code works once and ends old sessions | SEC-08, SEC-27 | `test_forgotten_password_is_reset_with_an_emailed_code` |

## 3. Closure of Remaining Items (18 December 2026)

| Item | SRS | Status & Evidence |
| --- | --- | --- |
| Database row-level security | SEC-01 | **Closed** — Migration `20261218_0003` provisions non-superuser role `obrs_app` (`NOBYPASSRLS`) and enables `FORCE ROW LEVEL SECURITY` on all tenant tables; `docker-compose.yml` connects `backend` & `worker` as `obrs_app` while Alembic uses `MIGRATION_DATABASE_URL`, and `deps.py` binds `app.current_tenant_id` via `set_config(..., true)` |
| Exchange to a cheaper seat | FR-091 | **Closed** — `GET /exchanges/{id}/preview` returns `credit_due`; `POST /exchanges/{id}/exchange` opens a `Refund` (`status="requested"`) for `abs(fare_delta)` capped at remaining captured settlement unless `forfeit_difference: true` (`test_exchange_to_cheaper_seat_opens_credit_refund`) |
| Exchange difference paid in cash | FR-091 | **Closed** — `POST /exchanges/{id}/settle-cash` settles positive exchange `fare_delta` against an open counter shift, recording `PaymentIntent`, `Settlement`, `CounterSale`, `CashMovement`, and balanced journal (`test_exchange_difference_paid_in_cash_at_counter`) |
| Effective-dated tax | Section 10 | **Closed** — `TaxRule` (`tax_rules`) table + `/api/v1/tax-rules` CRUD + `create_price_quote` resolution by `trip.service_date` (`test_effective_dated_tax_rules_apply_by_service_date`) |
| Status check constraints | Appendix H | **Closed** — Migration `20261218_0003` enforces PostgreSQL `CHECK` constraints on all 12 Appendix H document status tables plus `leg_inventory`, `booking_items`, and `cancellations` |
| Live gateways | INT-01, FR-083 | **Adapter-Verified (Credentials External)** — Live SMTP, SMS webhook, and external PSP HTTP adapters are implemented, reported on `/api/v1/system/health`, and verified with mocked live transports (`test_live_gateway_adapters_dispatch_when_configured`). Connecting production vendor credentials remains a deployment configuration step |

## 4. Automated Evidence

`python -m pytest -q` in `backend` runs 22 tests covering all 15 modules, security/ownership controls, effective-dated tax rules, counter cash & downgrade exchanges, and live gateway dispatch.
