ICT BMC   /   ENTERPRISE SOFTWARE ENGINEERING DIVISION

Online Bus Reservation System

OBRS

Software Requirements Specification

Document identifier     ICTBMC-OBRS-SRS-2026-001

Version     1.0 / Draft for stakeholder review

Issue date     8 December 2026

Prepared for     Bus operators, station teams and implementation partners

Organization     ICT BMC, Cambodia

Deployment     Cloud multi-tenant or on-premises

Languages and currencies     English / Khmer     •     USD / KHR

Reference structure     ISO/IEC/IEEE 29148:2018

Approvals     Pending

Operator policies, payment-provider behavior and service targets require stakeholder approval before launch.

# 2. Document Control

### 2.1 Document ownership

ICT BMC Enterprise Software Engineering Division maintains this proposed baseline for Cambodian intercity bus operators. The intended readers are operator management, planners, station staff, booking and finance teams, implementation engineers and acceptance testers.

### 2.2 Approval register

| Owner | Scope to approve | Status |
| --- | --- | --- |
| Operator director | Sales channels, stations and rollout | Pending |
| Operations lead | Segment inventory, schedules, swaps and boarding | Pending |
| Finance lead | Settlement, charge components, taxes, cash and refunds | Pending |
| Technology and privacy leads | Architecture, providers, access, retention and recovery | Pending |

### 2.3 Change procedure

Identify affected requirement IDs, ticket and inventory state changes, migration impact, backward compatibility and acceptance evidence. Preserve any approved baseline separately from its successor.

### 2.4 Document identity

ICTBMC-OBRS-SRS-2026-001. Version 1.0. Issued 8 December 2026 for review.

# 3. Revision History

| Version | Date | Change | Approval |
| --- | --- | --- | --- |
| 1.0 | 8 December 2026 | Initial intercity reservation, ticketing and boarding scope | Pending |

4. Table of Contents

2. Document Control  2

3. Revision History  3

5. Introduction  6

6. Overall Description  7

7. Functional Requirements  12

8. Business Rules  28

9. Non-Functional Requirements  31

10. Database Design  34

11. Entity Relationship Diagram (ERD)  96

12. System Architecture  113

13. System Workflows  116

14. User Interface Requirements  129

15. API Specifications  162

16. Role and Permission Matrix  195

17. Data Validation Rules  198

18. Error Handling  199

19. Security Requirements  200

20. Reporting Requirements  202

21. Integration Requirements  205

22. Acceptance Criteria  206

23. Test Scenarios (Given-When-Then)  220

24. Project Scope and Implementation Phases  232

25. Risks and Mitigation  233

26. Appendices  234

Contents  /  Appendices

Appendix A. Docker Compose Deployment Blueprint  235

Appendix B. Requirements Traceability Matrix  237

Appendix C. Database Data Dictionary Catalogue  247

Appendix D. API Endpoint Inventory  251

Appendix E. UI Screen Inventory and Navigation Map  252

Appendix F. Settlement and Accounting Export  255

Appendix G. Document Numbering Conventions  257

Appendix H. Business Document Status Transitions  258

Appendix I. Sample Business Data and Transaction Scenarios  260

Appendix J. Environment Variable and Configuration Specifications  261

Appendix K. Business Document Templates  262

Appendix L. Data Migration and Reconciliation Plan  263

Appendix M. Outstanding Stakeholder Decisions and Assumptions  264

Appendix N. Requirements Coverage Summary and Quality Control Report  265

Appendix O. Mermaid Diagram Source  269

# 5. Introduction

### 5.1 Purpose

Specify how a passenger finds a departure, buys a particular seat over particular legs, receives a usable ticket and boards. Operators need the same inventory at counters, online and during a vehicle substitution. Finance must account for captured funds even when a ticket cannot be issued.

### 5.2 Scope

Version 1 covers assigned-seat, direct intercity trips with intermediate stops, one operator and one departure per booking, one or several travelers, guest or account checkout, cash counters, hosted online payment, mobile and printable tickets, connected boarding and after-sales service. A deployment can host several isolated operators. Connections, cross-operator carts, parcel freight, fleet maintenance, GPS tracking and autonomous offline boarding decisions are deferred. An operator can use a controlled manual manifest during an outage.

### 5.3 Terms

| Term | Meaning |
| --- | --- |
| Call | One station occurrence in an ordered trip. The same physical station may appear twice. |
| Leg | Travel between consecutive calls. A journey from call 1 to call 3 consumes legs 1 and 2. |
| Hold | Time-limited ownership of the selected seat-legs pending confirmation. |
| PNR | Passenger-facing booking locator, distinct from a ticket serial, QR credential or identity proof. |
| Entitlement | One traveler's right to one seat on a defined departure and segment. |

### 5.4 Reference basis

The ICT BMC specification structure follows ISO/IEC/IEEE 29148:2018 as a requirements-engineering reference. The operator's approved timetable, tariff, agent permissions and signed provider agreements will supply the production values. Appendix M identifies their decision owners.

# 6. Overall Description

### 6.1 Product perspective

Online and counter channels share one transactional inventory. Published schedules and seat maps may be cached for discovery. A sale is settled only after the service rechecks the live allocation, accepted amount and traveler details. A booking contact can buy for several travelers without acquiring their individual account credentials.

System context of the Online Bus Reservation System

### 6.2 Product Functions Summary

The OBRS consists of 15 modules. The dependency column lists modules whose services or data the module requires; the phase column refers to Section 24.

| Module ID | Module Name | Required Capabilities | Depends on | Phase | Type | FRs |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | Operator identity and access | operators, staff, assignments, sessions | Operator provisioning | 1 | Core | 8 |
| M02 | Stations and route patterns | stations, routes, stop calls, distances | IAM; operator and station scope | 1 | Core | 8 |
| M03 | Fleet and seat layouts | layouts, seats, vehicles, restrictions | IAM; operator and station scope | 1 | Core | 8 |
| M04 | Timetables and departures | calendars, exceptions, trips, trip calls | IAM; operator and station scope | 1 | Core | 10 |
| M05 | Fares and quotations | fare rules, promotions, fee rules, quotes | IAM; operator and station scope | 1 | Core | 9 |
| M06 | Availability and seat holds | leg inventory, holds, hold items, inventory events | IAM; operator and station scope | 2 | Core | 8 |
| M07 | Passenger identity and contact | accounts, travelers, contacts, preferences | IAM; operator and station scope | 2 | Core | 9 |
| M08 | Reservations and sales channels | bookings, booking items, counter sales, booking events | IAM; operator and station scope | 2 | Core | 8 |
| M09 | Payments and reconciliation | payment intents, provider events, settlements, reconciliation cases | IAM; operator and station scope | 2 | Core | 8 |
| M10 | Ticket issue and verification | tickets, ticket tokens, artifacts, delivery attempts | IAM; operator and station scope | 2 | Core | 9 |
| M11 | Cancellation and exchange | policies, cancellations, exchanges, refunds | IAM; operator and station scope | 3 | Core | 9 |
| M12 | Boarding and manifests | manifests, device assignments, scans, boarding events | IAM; operator and station scope | 3 | Core | 9 |
| M13 | Disruptions and vehicle changes | incidents, swaps, reaccommodations, notices | IAM; operator and station scope | 3 | Core | 8 |
| M14 | Cash shifts and accounting export | shifts, cash movements, closings, journal exports | IAM; operator and station scope | 3 | Core | 8 |

6.2 Product Functions Summary

| Module ID | Module Name | Required Capabilities | Depends on | Phase | Type | FRs |
| --- | --- | --- | --- | --- | --- | --- |
| M15 | Audit, reporting and service messages | audit events, report runs, messages, imports | IAM; operator and station scope | 3 | Core | 9 |

Module dependency map

### 6.3 User classes

| Role code | User class (role) | Characteristics and typical use | Main modules |
| --- | --- | --- | --- |
| ADM | Operator administrator | Operator administrator duties within assigned operator and station. | IAM |
| PLAN | Service planner | Service planner duties within assigned operator and station. | NET, FLT, SCH |
| PRICE | Pricing manager | Pricing manager duties within assigned operator and station. | FAR |
| DISP | Dispatcher | Dispatcher duties within assigned operator and station. | INV, OPS |
| CARE | Customer support | Customer support duties within assigned operator and station. | CUS, BKG, CHG |
| AGENT | Counter agent | Counter agent duties within assigned operator and station. | NET, FLT, SCH, FAR, INV, BKG, TKT, FIN |
| FIN | Finance officer | Finance officer duties within assigned operator and station. | PAY, CHG, FIN |
| CREW | Boarding crew | Boarding crew duties within assigned operator and station. | TKT, BRD |

6.3 User classes

| Role code | User class (role) | Characteristics and typical use | Main modules |
| --- | --- | --- | --- |
| AUD | Operations auditor | Operations auditor duties within assigned operator and station. | AUD |
| PAX | Passenger or verified guest | Own reservations only. Guest scope expires after the verified journey. | SCH, FAR, INV, CUS, BKG, PAY, TKT, CHG |
| SYS | Scoped service worker | Event-specific service principal restricted by producer and tenant. | IAM, NET, FLT, SCH, FAR, INV, CUS, BKG, PAY, TKT, CHG, BRD, OPS, FIN, AUD |
| SUP | Station supervisor | Independent review of financial exceptions and station overrides. | BKG, CHG, BRD, OPS, FIN |

### 6.4 Operating environments

Mobile browsers support search, checkout and ticket display. Counters use desktop browsers and approved printers. Connected crew devices validate tickets. Operator data services run in cloud isolation or on a private Docker deployment.

### 6.5 Operating constraints

An issued ticket retains its purchased terms and historical pickup address. Operational changes need a revision and a passenger notification. A scheduled service date belongs to the origin even if a downstream boarding occurs after midnight.

### 6.6 Assumptions

The pilot has assigned seats, effective stop times, stable vehicle layouts, at least one trained supervisor and a PSP capable of transaction lookup. Each operator approves its currency and cutoff policy before production.

# 7. Functional Requirements

Each mandatory requirement has a measurable acceptance criterion in Section 22. A resource mapping indicates the API involved; action, field, ownership and state restrictions in Sections 15–19 apply in addition to module grants.

### 7.0 Requirement Summary by Module

| Module | Mandatory (M) | Optional (O) | Total | FR range |
| --- | --- | --- | --- | --- |
| M01 Operator identity and access | 8 | 0 | 8 | FR-001 – FR-008 |
| M02 Stations and route patterns | 8 | 0 | 8 | FR-009 – FR-016 |
| M03 Fleet and seat layouts | 8 | 0 | 8 | FR-017 – FR-024 |
| M04 Timetables and departures | 10 | 0 | 10 | FR-025 – FR-034 |
| M05 Fares and quotations | 9 | 0 | 9 | FR-035 – FR-043 |
| M06 Availability and seat holds | 8 | 0 | 8 | FR-044 – FR-051 |
| M07 Passenger identity and contact | 9 | 0 | 9 | FR-052 – FR-060 |
| M08 Reservations and sales channels | 8 | 0 | 8 | FR-061 – FR-068 |
| M09 Payments and reconciliation | 8 | 0 | 8 | FR-069 – FR-076 |
| M10 Ticket issue and verification | 9 | 0 | 9 | FR-077 – FR-085 |
| M11 Cancellation and exchange | 9 | 0 | 9 | FR-086 – FR-094 |
| M12 Boarding and manifests | 9 | 0 | 9 | FR-095 – FR-103 |
| M13 Disruptions and vehicle changes | 8 | 0 | 8 | FR-104 – FR-111 |
| M14 Cash shifts and accounting export | 8 | 0 | 8 | FR-112 – FR-119 |
| M15 Audit, reporting and service messages | 9 | 0 | 9 | FR-120 – FR-128 |
| Total | 128 | 0 | 128 |  |

### 7.1 M01 Operator identity and access

*Capabilities:* operators, staff, assignments, sessions. *Depends on:* Operator provisioning.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-001 | M | Isolate operators by session tenant | The system shall isolate operators by session tenant. Acceptance: AC-001 (Section 22). Trace: Rules: BR-IAM-01; Tables: operators; API: API-IAM-005; UI: UI-IAM-01 |
| FR-002 | M | Suspend new sales independently of existing travel | The system shall suspend new sales independently of existing travel. Acceptance: AC-002 (Section 22). Trace: Rules: BR-IAM-01; Tables: operators; API: API-IAM-003; UI: UI-IAM-01 |
| FR-003 | M | Revoke access when a staff account is disabled | The system shall revoke access when a staff account is disabled. Acceptance: AC-003 (Section 22). Trace: Rules: BR-IAM-02; Tables: staff; API: API-IAM-010; UI: UI-IAM-02 |
| FR-004 | M | Require a second factor for privileged work | The system shall require a second factor for privileged work. Acceptance: AC-004 (Section 22). Trace: Rules: BR-IAM-02; Tables: staff; API: API-IAM-008; UI: UI-IAM-02 |
| FR-005 | M | Restrict counter activity to assigned stations | The system shall restrict counter activity to assigned stations. Acceptance: AC-005 (Section 22). Trace: Tables: assignments; API: API-IAM-013; UI: UI-IAM-03 |
| FR-006 | M | Expire relief assignments at the scheduled instant | The system shall expire relief assignments at the scheduled instant. Acceptance: AC-006 (Section 22). Trace: Tables: assignments; API: API-IAM-014; UI: UI-IAM-03 |
| FR-007 | M | Bind one signed-in principal to each session | The system shall bind one signed-in principal to each session. Acceptance: AC-007 (Section 22). Trace: Tables: sessions; API: API-IAM-019; UI: UI-IAM-04 |
| FR-008 | M | Rotate refresh tokens after use | The system shall rotate refresh tokens after use. Acceptance: AC-008 (Section 22). Trace: Tables: sessions; API: API-IAM-020; UI: UI-IAM-04 |

### 7.2 M02 Stations and route patterns

*Capabilities:* stations, routes, stop calls, distances. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-009 | M | Publish boarding address and local time zone per station | The system shall publish boarding address and local time zone per station. Acceptance: AC-009 (Section 22). Trace: Rules: BR-NET-01; Tables: stations; API: API-NET-002; UI: UI-NET-01 |
| FR-010 | M | Retire a station from future route creation | The system shall retire a station from future route creation. Acceptance: AC-010 (Section 22). Trace: Rules: BR-NET-01; Tables: stations; API: API-NET-003; UI: UI-NET-01 |
| FR-011 | M | Version a route before changing its stopping pattern | The system shall version a route before changing its stopping pattern. Acceptance: AC-011 (Section 22). Trace: Rules: BR-NET-02; Tables: routes; API: API-NET-010; UI: UI-NET-02 |
| FR-012 | M | Reject duplicate route revision numbers | The system shall reject duplicate route revision numbers. Acceptance: AC-012 (Section 22). Trace: Rules: BR-NET-02; Tables: routes; API: API-NET-008; UI: UI-NET-02 |
| FR-013 | M | Distinguish repeated visits to the same station by stop occurrence | The system shall distinguish repeated visits to the same station by stop occurrence. Acceptance: AC-013 (Section 22). Trace: Tables: stop_calls; API: API-NET-013; UI: UI-NET-03 |
| FR-014 | M | Validate boarding and alighting permissions | The system shall validate boarding and alighting permissions. Acceptance: AC-014 (Section 22). Trace: Tables: stop_calls; API: API-NET-014; UI: UI-NET-03 |
| FR-015 | M | Store distance for each consecutive route leg | The system shall store distance for each consecutive route leg. Acceptance: AC-015 (Section 22). Trace: Tables: distances; API: API-NET-018; UI: UI-NET-04 |
| FR-016 | M | Reject nonpositive leg distances | The system shall reject nonpositive leg distances. Acceptance: AC-016 (Section 22). Trace: Tables: distances; API: API-NET-019; UI: UI-NET-04 |

### 7.3 M03 Fleet and seat layouts

*Capabilities:* layouts, seats, vehicles, restrictions. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-017 | M | Version seating layouts used by published departures | The system shall version seating layouts used by published departures. Acceptance: AC-017 (Section 22). Trace: Rules: BR-FLT-01; Tables: layouts; API: API-FLT-005; UI: UI-FLT-01 |
| FR-018 | M | Require unique deck-row-column positions | The system shall require unique deck-row-column positions. Acceptance: AC-018 (Section 22). Trace: Rules: BR-FLT-01; Tables: layouts; API: API-FLT-003; UI: UI-FLT-01 |
| FR-019 | M | Identify sellable seats separately from aisles and driver space | The system shall identify sellable seats separately from aisles and driver space. Acceptance: AC-019 (Section 22). Trace: Rules: BR-FLT-02; Tables: seats; API: API-FLT-008; UI: UI-FLT-02 |
| FR-020 | M | Preserve leading zeros on seat labels | The system shall preserve leading zeros on seat labels. Acceptance: AC-020 (Section 22). Trace: Rules: BR-FLT-02; Tables: seats; API: API-FLT-009; UI: UI-FLT-02 |
| FR-021 | M | Validate vehicle capacity against its assigned layout | The system shall validate vehicle capacity against its assigned layout. Acceptance: AC-021 (Section 22). Trace: Tables: vehicles; API: API-FLT-016; UI: UI-FLT-03 |
| FR-022 | M | Remove unavailable vehicles from future assignment | The system shall remove unavailable vehicles from future assignment. Acceptance: AC-022 (Section 22). Trace: Tables: vehicles; API: API-FLT-014; UI: UI-FLT-03 |
| FR-023 | M | Block a specific seat over a stated leg range | The system shall block a specific seat over a stated leg range. Acceptance: AC-023 (Section 22). Trace: Tables: restrictions; API: API-FLT-019; UI: UI-FLT-04 |
| FR-024 | M | Require resolution when blocking a sold seat | The system shall require resolution when blocking a sold seat. Acceptance: AC-024 (Section 22). Trace: Tables: restrictions; API: API-FLT-020; UI: UI-FLT-04 |

### 7.4 M04 Timetables and departures

*Capabilities:* calendars, exceptions, trips, trip calls. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-025 | M | Generate departures only on selected operating days | The system shall generate departures only on selected operating days. Acceptance: AC-025 (Section 22). Trace: Rules: BR-SCH-01; Tables: calendars; API: API-SCH-002; UI: UI-SCH-01 |
| FR-026 | M | Validate service date ranges | The system shall validate service date ranges. Acceptance: AC-026 (Section 22). Trace: Rules: BR-SCH-01; Tables: calendars; API: API-SCH-003; UI: UI-SCH-01 |
| FR-027 | M | Override the base calendar on one service date | The system shall override the base calendar on one service date. Acceptance: AC-027 (Section 22). Trace: Rules: BR-SCH-02; Tables: exceptions; API: API-SCH-007; UI: UI-SCH-02 |
| FR-028 | M | Reject conflicting overrides for one calendar date | The system shall reject conflicting overrides for one calendar date. Acceptance: AC-028 (Section 22). Trace: Rules: BR-SCH-02; Tables: exceptions; API: API-SCH-008; UI: UI-SCH-02 |
| FR-029 | M | Publish only departures with a validated timetable and layout | The system shall publish only departures with a validated timetable and layout. Acceptance: AC-029 (Section 22). Trace: Tables: trips; API: API-SCH-015, API-SCH-017; UI: UI-SCH-03, UI-SCH-11 |
| FR-030 | M | Prevent simultaneous vehicle assignments | The system shall prevent simultaneous vehicle assignments. Acceptance: AC-030 (Section 22). Trace: Tables: trips; API: API-SCH-016; UI: UI-SCH-03 |
| FR-031 | M | Preserve ordered instants across midnight | The system shall preserve ordered instants across midnight. Acceptance: AC-031 (Section 22). Trace: Tables: trip_calls; API: API-SCH-021; UI: UI-SCH-04 |
| FR-032 | M | Reject a stop departure earlier than its arrival | The system shall reject a stop departure earlier than its arrival. Acceptance: AC-032 (Section 22). Trace: Tables: trip_calls; API: API-SCH-022; UI: UI-SCH-04 |
| FR-033 | M | Passenger departure search | The system shall return published trips calling at the requested origin before the destination on the requested pickup-local date, with boarding time, arrival date, duration, availability and starting fare. Acceptance: AC-033 (Section 22). Trace: Tables: trips, trip_calls, stop_calls, fare_rules; API: API-SCH-017; UI: UI-SCH-03, UI-SCH-11 |
| FR-034 | M | Accessible availability view | The system shall show an equivalent labeled seat list and seat grid for the selected trip segment without revealing the identities of occupants. Acceptance: AC-034 (Section 22). Trace: Tables: leg_inventory, seats, restrictions; API: API-SCH-019; UI: UI-SCH-03, UI-INV-12 |

### 7.5 M05 Fares and quotations

*Capabilities:* fare rules, promotions, fee rules, quotes. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-035 | M | Select the effective segment and class fare on service date | The system shall select the effective segment and class fare on service date. Acceptance: AC-035 (Section 22). Trace: Rules: BR-FAR-01; Tables: fare_rules; API: API-FAR-002; UI: UI-FAR-01 |
| FR-036 | M | Resolve equally specific competing rules before publication | The system shall resolve equally specific competing rules before publication. Acceptance: AC-036 (Section 22). Trace: Rules: BR-FAR-01; Tables: fare_rules; API: API-FAR-003; UI: UI-FAR-01 |
| FR-037 | M | Apply an eligible promotional discount once per qualifying passenger | The system shall apply an eligible promotional discount once per qualifying passenger. Acceptance: AC-037 (Section 22). Trace: Rules: BR-FAR-02; Tables: promotions; API: API-FAR-007; UI: UI-FAR-02 |
| FR-038 | M | Enforce the redemption ceiling at commit | The system shall enforce the redemption ceiling at commit. Acceptance: AC-038 (Section 22). Trace: Rules: BR-FAR-02; Tables: promotions; API: API-FAR-008; UI: UI-FAR-02 |
| FR-039 | M | Apply a per-booking fee once irrespective of passenger count | The system shall apply a per-booking fee once irrespective of passenger count. Acceptance: AC-039 (Section 22). Trace: Tables: fee_rules; API: API-FAR-012; UI: UI-FAR-03 |
| FR-040 | M | Snapshot fee refundability on confirmation | The system shall snapshot fee refundability on confirmation. Acceptance: AC-040 (Section 22). Trace: Tables: fee_rules; API: API-FAR-013; UI: UI-FAR-03 |
| FR-041 | M | Bind quote to itinerary, traveler mix, currency and expiry | The system shall bind quote to itinerary, traveler mix, currency and expiry. Acceptance: AC-041 (Section 22). Trace: Tables: quotes; API: API-FAR-018; UI: UI-FAR-04, UI-FAR-13 |
| FR-042 | M | Display all mandatory charges before payment | The system shall display all mandatory charges before payment. Acceptance: AC-042 (Section 22). Trace: Tables: quotes; API: API-FAR-017; UI: UI-FAR-04 |
| FR-043 | M | Price and expiry disclosure | The system shall show the controlling currency, quoted total, mandatory charges and expiry before an account holder or guest authorizes payment. Acceptance: AC-043 (Section 22). Trace: Tables: quotes, fee_rules, promotions; API: API-FAR-018; UI: UI-FAR-04, UI-FAR-13 |

### 7.6 M06 Availability and seat holds

*Capabilities:* leg inventory, holds, hold items, inventory events. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-044 | M | Allocate each seat-leg once across all sales channels | The system shall allocate each seat-leg once across all sales channels. Acceptance: AC-044 (Section 22). Trace: Rules: BR-INV-01; Tables: leg_inventory; API: API-INV-002, API-SCH-019; UI: UI-INV-01, UI-SCH-03, UI-INV-12 |
| FR-045 | M | Allow seat reuse on adjacent nonoverlapping journeys | The system shall allow seat reuse on adjacent nonoverlapping journeys. Acceptance: AC-045 (Section 22). Trace: Rules: BR-INV-01; Tables: leg_inventory; API: API-INV-002, API-SCH-019; UI: UI-INV-01, UI-SCH-03, UI-INV-12 |
| FR-046 | M | Create a time-limited hold for all requested seats in one transaction | The system shall create a time-limited hold for all requested seats in one transaction. Acceptance: AC-046 (Section 22). Trace: Rules: BR-INV-02; Tables: holds; API: API-INV-007; UI: UI-INV-02, UI-INV-12 |
| FR-047 | M | Use authoritative server time for expiry | The system shall use authoritative server time for expiry. Acceptance: AC-047 (Section 22). Trace: Rules: BR-INV-02; Tables: holds; API: API-INV-005; UI: UI-INV-02 |
| FR-048 | M | Expand each held seat range into consecutive legs | The system shall expand each held seat range into consecutive legs. Acceptance: AC-048 (Section 22). Trace: Tables: hold_items; API: API-INV-010; UI: UI-INV-03 |
| FR-049 | M | Reject a hold containing overlapping duplicate selections | The system shall reject a hold containing overlapping duplicate selections. Acceptance: AC-049 (Section 22). Trace: Tables: hold_items; API: API-INV-010; UI: UI-INV-03 |
| FR-050 | M | Append attributable allocation and release events | The system shall append attributable allocation and release events. Acceptance: AC-050 (Section 22). Trace: Tables: inventory_events; API: API-INV-012; UI: UI-INV-04 |
| FR-051 | M | Release only inventory still owned by the expiring hold | The system shall release only inventory still owned by the expiring hold. Acceptance: AC-051 (Section 22). Trace: Tables: inventory_events; API: API-INV-012; UI: UI-INV-04 |

### 7.7 M07 Passenger identity and contact

*Capabilities:* accounts, travelers, contacts, preferences. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-052 | M | Verify contact ownership before exposing booking history | The system shall verify contact ownership before exposing booking history. Acceptance: AC-052 (Section 22). Trace: Rules: BR-CUS-01; Tables: accounts; API: API-CUS-005; UI: UI-CUS-01 |
| FR-053 | M | Keep passenger accounts separate across operators | The system shall keep passenger accounts separate across operators. Acceptance: AC-053 (Section 22). Trace: Rules: BR-CUS-01; Tables: accounts; API: API-CUS-003; UI: UI-CUS-01 |
| FR-054 | M | Support several named travelers booked by one contact | The system shall support several named travelers booked by one contact. Acceptance: AC-054 (Section 22). Trace: Rules: BR-CUS-02; Tables: travelers; API: API-CUS-008; UI: UI-CUS-02 |
| FR-055 | M | Preserve Khmer and Latin names on issue | The system shall preserve Khmer and Latin names on issue. Acceptance: AC-055 (Section 22). Trace: Rules: BR-CUS-02; Tables: travelers; API: API-CUS-009; UI: UI-CUS-02 |
| FR-056 | M | Capture a reachable service contact for guest bookings | The system shall capture a reachable service contact for guest bookings. Acceptance: AC-056 (Section 22). Trace: Tables: contacts; API: API-CUS-013; UI: UI-CUS-03 |
| FR-057 | M | Mask contact details on shared counters | The system shall mask contact details on shared counters. Acceptance: AC-057 (Section 22). Trace: Tables: contacts; API: API-CUS-014; UI: UI-CUS-03 |
| FR-058 | M | Maintain separate promotional and service preferences | The system shall maintain separate promotional and service preferences. Acceptance: AC-058 (Section 22). Trace: Tables: preferences; API: API-CUS-018; UI: UI-CUS-04, UI-CUS-17 |
| FR-059 | M | Evaluate current consent at dispatch | The system shall evaluate current consent at dispatch. Acceptance: AC-059 (Section 22). Trace: Tables: preferences; API: API-CUS-019; UI: UI-CUS-04, UI-CUS-17 |
| FR-060 | M | Guest retrieval challenge | The system shall issue a limited guest session only after a challenge sent to the booking contact is correctly completed, binding the grant to the booking and requested action. Acceptance: AC-060 (Section 22). Trace: Tables: sessions, contacts, bookings; API: API-IAM-022, API-BKG-006; UI: UI-AUT-01, UI-BKG-01, UI-PAY-14, UI-BKG-15 |

### 7.8 M08 Reservations and sales channels

*Capabilities:* bookings, booking items, counter sales, booking events. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-061 | M | Confirm only a valid hold with an accepted settlement | The system shall confirm only a valid hold with an accepted settlement. Acceptance: AC-061 (Section 22). Trace: Rules: BR-BKG-01; Tables: bookings; API: API-BKG-005; UI: UI-BKG-01 |
| FR-062 | M | Do not disclose records on PNR alone | The system shall require a scoped retrieval challenge in addition to the PNR. Acceptance: AC-062 (Section 22). Trace: Rules: BR-BKG-01; Tables: bookings; API: API-BKG-006; UI: UI-BKG-01, UI-PAY-14, UI-BKG-15 |
| FR-063 | M | Assign each traveler one entitlement for a specific trip segment | The system shall assign each traveler one entitlement for a specific trip segment. Acceptance: AC-063 (Section 22). Trace: Rules: BR-BKG-02; Tables: booking_items; API: API-BKG-009; UI: UI-BKG-02 |
| FR-064 | M | Retain item-level fare allocation on partial cancellation | The system shall retain item-level fare allocation on partial cancellation. Acceptance: AC-064 (Section 22). Trace: Rules: BR-BKG-02; Tables: booking_items; API: API-BKG-009; UI: UI-BKG-02 |
| FR-065 | M | Use the same inventory checks for assisted sales | The system shall use the same inventory checks for assisted sales. Acceptance: AC-065 (Section 22). Trace: Tables: counter_sales; API: API-BKG-012; UI: UI-BKG-03 |
| FR-066 | M | Record the cashier and open shift on cash sales | The system shall record the cashier and open shift on cash sales. Acceptance: AC-066 (Section 22). Trace: Tables: counter_sales; API: API-BKG-011; UI: UI-BKG-03 |
| FR-067 | M | Retain a chronological reservation history | The system shall retain a chronological reservation history. Acceptance: AC-067 (Section 22). Trace: Tables: booking_events; API: API-BKG-015; UI: UI-BKG-04 |
| FR-068 | M | Correlate retries with the original reservation action | The system shall correlate retries with the original reservation action. Acceptance: AC-068 (Section 22). Trace: Tables: booking_events; API: API-BKG-015; UI: UI-BKG-04 |

### 7.9 M09 Payments and reconciliation

*Capabilities:* payment intents, provider events, settlements, reconciliation cases. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-069 | M | Bind each payment attempt to the expected amount and currency | The system shall bind each payment attempt to the expected amount and currency. Acceptance: AC-069 (Section 22). Trace: Rules: BR-PAY-01; Tables: payment_intents; API: API-PAY-003; UI: UI-PAY-01, UI-PAY-14 |
| FR-070 | M | Reuse the initial result for identical payment retries | The system shall reuse the initial result for identical payment retries. Acceptance: AC-070 (Section 22). Trace: Rules: BR-PAY-01; Tables: payment_intents; API: API-PAY-002; UI: UI-PAY-01 |
| FR-071 | M | Authenticate and deduplicate provider notifications | The system shall authenticate and deduplicate provider notifications. Acceptance: AC-071 (Section 22). Trace: Rules: BR-PAY-02; Tables: provider_events; API: API-PAY-007; UI: UI-PAY-02 |
| FR-072 | M | Quarantine unmatched provider events for reconciliation | The system shall quarantine unmatched provider events for reconciliation. Acceptance: AC-072 (Section 22). Trace: Rules: BR-PAY-02; Tables: provider_events; API: API-PAY-006; UI: UI-PAY-02 |
| FR-073 | M | Record captured funds even if the hold has expired | The system shall record captured funds even if the hold has expired. Acceptance: AC-073 (Section 22). Trace: Tables: settlements; API: API-PAY-010; UI: UI-PAY-03 |
| FR-074 | M | Reconcile currency using a stored exchange-rate snapshot | The system shall reconcile currency using a stored exchange-rate snapshot. Acceptance: AC-074 (Section 22). Trace: Tables: settlements; API: API-PAY-009; UI: UI-PAY-03 |
| FR-075 | M | Track unmatched or late captures to a documented outcome | The system shall track unmatched or late captures to a documented outcome. Acceptance: AC-075 (Section 22). Trace: Tables: reconciliation_cases; API: API-PAY-015; UI: UI-PAY-04 |
| FR-076 | M | Require independent evidence before marking a variance resolved | The system shall require independent evidence before marking a variance resolved. Acceptance: AC-076 (Section 22). Trace: Tables: reconciliation_cases; API: API-PAY-013; UI: UI-PAY-04 |

### 7.10 M10 Ticket issue and verification

*Capabilities:* tickets, ticket tokens, artifacts, delivery attempts. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-077 | M | Issue exactly one active ticket per confirmed entitlement | The system shall issue exactly one active ticket per confirmed entitlement. Acceptance: AC-077 (Section 22). Trace: Rules: BR-TKT-01; Tables: tickets; API: API-TKT-005; UI: UI-TKT-01 |
| FR-078 | M | Preserve superseded revisions on exchange | The system shall preserve superseded revisions on exchange. Acceptance: AC-078 (Section 22). Trace: Rules: BR-TKT-01; Tables: tickets; API: API-TKT-006; UI: UI-TKT-01 |
| FR-079 | M | Use an opaque verifiable boarding credential without embedded passenger contact | The system shall use an opaque verifiable boarding credential without embedded passenger contact. Acceptance: AC-079 (Section 22). Trace: Rules: BR-TKT-02; Tables: ticket_tokens; API: API-TKT-010; UI: UI-TKT-02 |
| FR-080 | M | Invalidate a replaced credential | The system shall invalidate a replaced credential. Acceptance: AC-080 (Section 22). Trace: Rules: BR-TKT-02; Tables: ticket_tokens; API: API-TKT-009; UI: UI-TKT-02 |
| FR-081 | M | Produce printable and mobile tickets with local boarding details | The system shall produce printable and mobile tickets with local boarding details. Acceptance: AC-081 (Section 22). Trace: Tables: artifacts; API: API-TKT-013; UI: UI-TKT-03, UI-BKG-15, UI-TKT-18 |
| FR-082 | M | Regenerate a ticket from the issued snapshot | The system shall regenerate a ticket from the issued snapshot. Acceptance: AC-082 (Section 22). Trace: Tables: artifacts; API: API-TKT-012; UI: UI-TKT-03 |
| FR-083 | M | Track ticket delivery separately from issuance | The system shall track ticket delivery separately from issuance. Acceptance: AC-083 (Section 22). Trace: Tables: delivery_attempts; API: API-TKT-016; UI: UI-TKT-04 |
| FR-084 | M | Retry delivery without creating another travel entitlement | The system shall retry delivery without creating another travel entitlement. Acceptance: AC-084 (Section 22). Trace: Tables: delivery_attempts; API: API-TKT-015; UI: UI-TKT-04 |
| FR-085 | M | Portable boarding pass | The system shall allow an authorized purchaser to retrieve the current mobile ticket and printable artifact even if initial email delivery failed. Acceptance: AC-085 (Section 22). Trace: Tables: tickets, artifacts, delivery_attempts; API: API-TKT-013, API-TKT-016; UI: UI-TKT-03, UI-BKG-15, UI-TKT-18, UI-TKT-04 |

### 7.11 M11 Cancellation and exchange

*Capabilities:* policies, cancellations, exchanges, refunds. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-086 | M | Version cancellation terms and bind the applicable policy to sale | The system shall version cancellation terms and bind the applicable policy to sale. Acceptance: AC-086 (Section 22). Trace: Rules: BR-CHG-01; Tables: policies; API: API-CHG-002; UI: UI-CHG-01 |
| FR-087 | M | Evaluate cutoff at the boarding stop departure | The system shall evaluate cutoff at the boarding stop departure. Acceptance: AC-087 (Section 22). Trace: Rules: BR-CHG-01; Tables: policies; API: API-CHG-003; UI: UI-CHG-01 |
| FR-088 | M | Cancel selected eligible items without voiding the group | The system shall cancel selected eligible items without voiding the group. Acceptance: AC-088 (Section 22). Trace: Rules: BR-CHG-02; Tables: cancellations; API: API-CHG-010; UI: UI-CHG-02, UI-CHG-16 |
| FR-089 | M | Serialize cancellation against boarding | The system shall serialize cancellation against boarding. Acceptance: AC-089 (Section 22). Trace: Rules: BR-CHG-02; Tables: cancellations; API: API-CHG-008; UI: UI-CHG-02 |
| FR-090 | M | Secure replacement inventory before relinquishing the original | The system shall secure replacement inventory before relinquishing the original. Acceptance: AC-090 (Section 22). Trace: Tables: exchanges; API: API-CHG-017; UI: UI-CHG-03, UI-CHG-16 |
| FR-091 | M | Collect approved positive fare differences before exchange commits | The system shall collect approved positive fare differences before exchange commits. Acceptance: AC-091 (Section 22). Trace: Tables: exchanges; API: API-CHG-015; UI: UI-CHG-03 |
| FR-092 | M | Compute refund from paid refundable components less penalty | The system shall compute refund from paid refundable components less penalty. Acceptance: AC-092 (Section 22). Trace: Tables: refunds; API: API-CHG-024; UI: UI-CHG-04 |
| FR-093 | M | Cap cumulative refunds against the captured amount | The system shall cap cumulative refunds against the captured amount. Acceptance: AC-093 (Section 22). Trace: Tables: refunds; API: API-CHG-022; UI: UI-CHG-04 |
| FR-094 | M | Change preview and confirmation | The system shall present the selected traveler, original journey, fare difference or refund, retained fees and policy version before an irreversible change request. Acceptance: AC-094 (Section 22). Trace: Tables: booking_items, policies, quotes; API: API-CHG-012, API-CHG-019; UI: UI-CHG-02, UI-CHG-03 |

### 7.12 M12 Boarding and manifests

*Capabilities:* manifests, device assignments, scans, boarding events. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-095 | M | Generate a boarding list specific to trip and pickup stop | The system shall generate a boarding list specific to trip and pickup stop. Acceptance: AC-095 (Section 22). Trace: Rules: BR-BRD-01; Tables: manifests; API: API-BRD-005; UI: UI-BRD-01 |
| FR-096 | M | Stamp every manifest snapshot with its revision and generation time | The system shall stamp every manifest snapshot with its revision and generation time. Acceptance: AC-096 (Section 22). Trace: Rules: BR-BRD-01; Tables: manifests; API: API-BRD-003; UI: UI-BRD-01 |
| FR-097 | M | Limit scanner access to its assigned trip and active shift | The system shall limit scanner access to its assigned trip and active shift. Acceptance: AC-097 (Section 22). Trace: Rules: BR-BRD-02; Tables: device_assignments; API: API-BRD-008; UI: UI-BRD-02 |
| FR-098 | M | Revoke a lost device from connected access | The system shall revoke a lost device from connected access. Acceptance: AC-098 (Section 22). Trace: Rules: BR-BRD-02; Tables: device_assignments; API: API-BRD-009; UI: UI-BRD-02 |
| FR-099 | M | Accept a current ticket once at its authorized boarding point | The system shall accept a current ticket once at its authorized boarding point. Acceptance: AC-099 (Section 22). Trace: Tables: scans; API: API-BRD-014; UI: UI-BRD-03 |
| FR-100 | M | Reject wrong-trip and wrong-stop scans explicitly | The system shall reject wrong-trip and wrong-stop scans explicitly. Acceptance: AC-100 (Section 22). Trace: Tables: scans; API: API-BRD-013; UI: UI-BRD-03 |
| FR-101 | M | Record manual boarding corrections with a supervisor reason | The system shall record manual boarding corrections with a supervisor reason. Acceptance: AC-101 (Section 22). Trace: Tables: boarding_events; API: API-BRD-018; UI: UI-BRD-04 |
| FR-102 | M | Distinguish missed boarding from cancellation | The system shall distinguish missed boarding from cancellation. Acceptance: AC-102 (Section 22). Trace: Tables: boarding_events; API: API-BRD-017; UI: UI-BRD-04 |
| FR-103 | M | Station outage reconciliation | The system shall label an offline manifest with its trip, pickup and snapshot time, require a supervisor for manual admission and reconcile each manual entry when connected. Acceptance: AC-103 (Section 22). Trace: Tables: manifests, boarding_events, scans; API: API-BRD-005, API-BRD-018; UI: UI-BRD-01, UI-BRD-04 |

### 7.13 M13 Disruptions and vehicle changes

*Capabilities:* incidents, swaps, reaccommodations, notices. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-104 | M | Record delays and cancellations against the affected trip | The system shall record delays and cancellations against the affected trip. Acceptance: AC-104 (Section 22). Trace: Rules: BR-OPS-01; Tables: incidents; API: API-OPS-005; UI: UI-OPS-01 |
| FR-105 | M | Show original and revised times together | The system shall show original and revised times together. Acceptance: AC-105 (Section 22). Trace: Rules: BR-OPS-01; Tables: incidents; API: API-OPS-003; UI: UI-OPS-01 |
| FR-106 | M | Revalidate seat and accessibility attributes on vehicle replacement | The system shall revalidate seat and accessibility attributes on vehicle replacement. Acceptance: AC-106 (Section 22). Trace: Rules: BR-OPS-02; Tables: swaps; API: API-OPS-011; UI: UI-OPS-02 |
| FR-107 | M | Pause affected sales during swap reconciliation | The system shall pause affected sales during swap reconciliation. Acceptance: AC-107 (Section 22). Trace: Rules: BR-OPS-02; Tables: swaps; API: API-OPS-009; UI: UI-OPS-02 |
| FR-108 | M | Offer verified alternatives to displaced travelers | The system shall offer verified alternatives to displaced travelers. Acceptance: AC-108 (Section 22). Trace: Tables: reaccommodations; API: API-OPS-017; UI: UI-OPS-03 |
| FR-109 | M | Retain an auditable decline and eligible refund path | The system shall retain an auditable decline and eligible refund path. Acceptance: AC-109 (Section 22). Trace: Tables: reaccommodations; API: API-OPS-015; UI: UI-OPS-03 |
| FR-110 | M | Notify only affected active travelers once per disruption revision | The system shall notify only affected active travelers once per disruption revision. Acceptance: AC-110 (Section 22). Trace: Tables: notices; API: API-OPS-023; UI: UI-OPS-04 |
| FR-111 | M | Publish Khmer and English notice versions independently | The system shall publish Khmer and English notice versions independently. Acceptance: AC-111 (Section 22). Trace: Tables: notices; API: API-OPS-021; UI: UI-OPS-04 |

### 7.14 M14 Cash shifts and accounting export

*Capabilities:* shifts, cash movements, closings, journal exports. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-112 | M | Prevent overlapping open till shifts for one cashier and till | The system shall prevent overlapping open till shifts for one cashier and till. Acceptance: AC-112 (Section 22). Trace: Rules: BR-FIN-01; Tables: shifts; API: API-FIN-006; UI: UI-FIN-01 |
| FR-113 | M | Keep drawer totals separate by tender currency | The system shall keep drawer totals separate by tender currency. Acceptance: AC-113 (Section 22). Trace: Rules: BR-FIN-01; Tables: shifts; API: API-FIN-005; UI: UI-FIN-01 |
| FR-114 | M | Record immutable receipts and authorized cash payouts | The system shall record immutable receipts and authorized cash payouts. Acceptance: AC-114 (Section 22). Trace: Rules: BR-FIN-02; Tables: cash_movements; API: API-FIN-010; UI: UI-FIN-02 |
| FR-115 | M | Correct erroneous cash entries through linked reversals | The system shall correct erroneous cash entries through linked reversals. Acceptance: AC-115 (Section 22). Trace: Rules: BR-FIN-02; Tables: cash_movements; API: API-FIN-009; UI: UI-FIN-02 |
| FR-116 | M | Calculate variance from counted cash less expected cash | The system shall calculate variance from counted cash less expected cash. Acceptance: AC-116 (Section 22). Trace: Tables: closings; API: API-FIN-015; UI: UI-FIN-03 |
| FR-117 | M | Require supervisor disposition of nonzero variances | The system shall require supervisor disposition of nonzero variances. Acceptance: AC-117 (Section 22). Trace: Tables: closings; API: API-FIN-013; UI: UI-FIN-03 |
| FR-118 | M | Export balanced postings per event and currency | The system shall export balanced postings per event and currency. Acceptance: AC-118 (Section 22). Trace: Tables: journal_exports; API: API-FIN-019; UI: UI-FIN-04 |
| FR-119 | M | Reuse event references on export replay | The system shall reuse event references on export replay. Acceptance: AC-119 (Section 22). Trace: Tables: journal_exports; API: API-FIN-018; UI: UI-FIN-04 |

### 7.15 M15 Audit, reporting and service messages

*Capabilities:* audit events, report runs, messages, imports. *Depends on:* IAM; operator and station scope.

| Req ID | Prio | Requirement Title | Detailed Functional Specification |
| --- | --- | --- | --- |
| FR-120 | M | Record operator, actor, reason and time for privileged overrides | The system shall record operator, actor, reason and time for privileged overrides. Acceptance: AC-120 (Section 22). Trace: Rules: BR-AUD-01; Tables: audit_events; API: API-AUD-002; UI: UI-AUD-01 |
| FR-121 | M | Exclude payment secrets from audit details | The system shall exclude payment secrets from audit details. Acceptance: AC-121 (Section 22). Trace: Rules: BR-AUD-01; Tables: audit_events; API: API-AUD-002; UI: UI-AUD-01 |
| FR-122 | M | Apply the requester's operator and station scope to every report | The system shall apply the requester's operator and station scope to every report. Acceptance: AC-122 (Section 22). Trace: Rules: BR-AUD-02; Tables: report_runs; API: API-AUD-007; UI: UI-AUD-02 |
| FR-123 | M | Reproduce report totals at a recorded cutoff | The system shall reproduce report totals at a recorded cutoff. Acceptance: AC-123 (Section 22). Trace: Rules: BR-AUD-02; Tables: report_runs; API: API-AUD-005; UI: UI-AUD-02 |
| FR-124 | M | Queue booking confirmations and notices independently of checkout success | The system shall queue booking confirmations and notices independently of checkout success. Acceptance: AC-124 (Section 22). Trace: Tables: messages; API: API-AUD-011; UI: UI-AUD-03 |
| FR-125 | M | Suppress repeated dispatch of the same occurrence | The system shall suppress repeated dispatch of the same occurrence. Acceptance: AC-125 (Section 22). Trace: Tables: messages; API: API-AUD-010; UI: UI-AUD-03 |
| FR-126 | M | Stage and validate timetable and fleet imports before publication | The system shall stage and validate timetable and fleet imports before publication. Acceptance: AC-126 (Section 22). Trace: Tables: imports; API: API-AUD-016; UI: UI-AUD-04 |
| FR-127 | M | Use stable source identifiers on replay | The system shall use stable source identifiers on replay. Acceptance: AC-127 (Section 22). Trace: Tables: imports; API: API-AUD-017; UI: UI-AUD-04 |
| FR-128 | M | Leg load calculation | The system shall calculate load using occupied seat-legs divided by sellable seat-legs at a consistent cutoff, and keep traveler totals separate. Acceptance: AC-128 (Section 22). Trace: Tables: leg_inventory, booking_items, trip_calls; API: API-AUD-007; UI: UI-AUD-02 |

# 8. Business Rules

These rules bind the counter, passenger channel and background workers to the same inventory and finance decisions.

### 8.1 Business Rule Register

| Rule ID | Rule Name | Mandatory Specification | Exceptions and Governance |
| --- | --- | --- | --- |
| BR-IAM-01 | Operators | Isolate operators by session tenant. Given two operators with route PP01, each sees only its own route. | Applies to operator identity and access across enabled sales channels. |
| BR-IAM-02 | Staff | Revoke access when a staff account is disabled. The next protected request from the disabled account is denied. | Applies to operator identity and access across enabled sales channels. |
| BR-NET-01 | Stations | Publish boarding address and local time zone per station. Two city terminals display different station codes and boarding addresses. | Applies to stations and route patterns across enabled sales channels. |
| BR-NET-02 | Routes | Version a route before changing its stopping pattern. An already published trip still references revision 1 after revision 2 is created. | Applies to stations and route patterns across enabled sales channels. |
| BR-FLT-01 | Layouts | Version seating layouts used by published departures. Changing row 4 creates a new revision while issued tickets retain their seat IDs. | Applies to fleet and seat layouts across enabled sales channels. |
| BR-FLT-02 | Seats | Identify sellable seats separately from aisles and driver space. A 40-seat layout exposes exactly 40 selectable seats and no aisle cells. | Applies to fleet and seat layouts across enabled sales channels. |
| BR-SCH-01 | Calendars | Generate departures only on selected operating days. A Monday-only four-week window generates four departures. | Applies to timetables and departures across enabled sales channels. |
| BR-SCH-02 | Exceptions | Override the base calendar on one service date. Removing one of four Mondays leaves three departures. | Applies to timetables and departures across enabled sales channels. |
| BR-FAR-01 | Fare rules | Select the effective segment and class fare on service date. A future USD 14 fare leaves today's USD 12 quote unchanged. | Applies to fares and quotations across enabled sales channels. |
| BR-FAR-02 | Promotions | Apply an eligible promotional discount once per qualifying passenger. Two USD 12 fares with USD 1 off each total USD 22 before fees. | Applies to fares and quotations across enabled sales channels. |
| BR-INV-01 | Leg inventory | Allocate each seat-leg once across all sales channels. Web and counter requests racing for 04A on leg 2 produce one winner. | Applies to availability and seat holds across enabled sales channels. |

8.1 Business Rule Register

| Rule ID | Rule Name | Mandatory Specification | Exceptions and Governance |
| --- | --- | --- | --- |
| BR-INV-02 | Holds | Create a time-limited hold for all requested seats in one transaction. If one of two seats is unavailable neither seat is newly held. | Applies to availability and seat holds across enabled sales channels. |
| BR-CUS-01 | Accounts | Verify contact ownership before exposing booking history. An unverified account cannot list bookings by matching email alone. | Applies to passenger identity and contact across enabled sales channels. |
| BR-CUS-02 | Travelers | Support several named travelers booked by one contact. One purchaser booking two seats creates two independently named travelers. | Applies to passenger identity and contact across enabled sales channels. |
| BR-BKG-01 | Bookings | Confirm only a valid hold with an accepted settlement. A provider success on a live matching hold confirms one PNR. | Applies to reservations and sales channels across enabled sales channels. |
| BR-BKG-02 | Booking items | Assign each traveler one entitlement for a specific trip segment. Two travelers receive two independently cancellable items. | Applies to reservations and sales channels across enabled sales channels. |
| BR-PAY-01 | Payment intents | Bind each payment attempt to the expected amount and currency. A USD 23 callback cannot settle a USD 24 reservation. | Applies to payments and reconciliation across enabled sales channels. |
| BR-PAY-02 | Provider events | Authenticate and deduplicate provider notifications. A duplicate verified success produces one settlement. | Applies to payments and reconciliation across enabled sales channels. |
| BR-TKT-01 | Tickets | Issue exactly one active ticket per confirmed entitlement. Repeating an issuance message returns the same active ticket ID. | Applies to ticket issue and verification across enabled sales channels. |
| BR-TKT-02 | Ticket tokens | Use an opaque verifiable boarding credential without embedded passenger contact. Decoding the fixture QR reveals neither phone number nor email. | Applies to ticket issue and verification across enabled sales channels. |
| BR-CHG-01 | Policies | Version cancellation terms and bind the applicable policy to sale. A cancellation uses the terms accepted when the ticket was sold. | Applies to cancellation and exchange across enabled sales channels. |
| BR-CHG-02 | Cancellations | Cancel selected eligible items without voiding the group. Cancelling one of two travelers leaves one active ticket. | Applies to cancellation and exchange across enabled sales channels. |
| BR-BRD-01 | Manifests | Generate a boarding list specific to trip and pickup stop. Travelers boarding at stop 2 do not appear on stop 1's pickup list. | Applies to boarding and manifests across enabled sales channels. |
| BR-BRD-02 | Device assignments | Limit scanner access to its assigned trip and active shift. A device assigned to trip T01 cannot board T02. | Applies to boarding and manifests across enabled sales channels. |
| BR-OPS-01 | Incidents | Record delays and cancellations against the affected trip. One delay on T01 leaves T02's timing unchanged. | Applies to disruptions and vehicle changes across enabled sales channels. |

8.1 Business Rule Register

| Rule ID | Rule Name | Mandatory Specification | Exceptions and Governance |
| --- | --- | --- | --- |
| BR-OPS-02 | Swaps | Revalidate seat and accessibility attributes on vehicle replacement. A missing equivalent seat routes its traveler to manual review. | Applies to disruptions and vehicle changes across enabled sales channels. |
| BR-FIN-01 | Shifts | Prevent overlapping open till shifts for one cashier and till. A second simultaneous shift-open request returns a conflict. | Applies to cash shifts and accounting export across enabled sales channels. |
| BR-FIN-02 | Cash movements | Record immutable receipts and authorized cash payouts. A USD 24 cash sale adds USD 24 to expected drawer cash. | Applies to cash shifts and accounting export across enabled sales channels. |
| BR-AUD-01 | Audit events | Record operator, actor, reason and time for privileged overrides. A forced seat reassignment creates a trace to both old and new seats. | Applies to audit, reporting and service messages across enabled sales channels. |
| BR-AUD-02 | Report runs | Apply the requester's operator and station scope to every report. A station-only report contains no other station's counter sales. | Applies to audit, reporting and service messages across enabled sales channels. |

# 9. Non-Functional Requirements

Non-functional requirements are measurable. Targets marked "Proposed" are ICT BMC proposals pending stakeholder confirmation (Appendix M). The reference workload for performance targets is defined in NFR rows "Concurrent users" and "Large dataset handling". Security requirements are specified separately in Section 19.

### 9.1 Quality Attribute Requirements

| NFR ID | Category | Attribute | Measurable Requirement Specification |
| --- | --- | --- | --- |
| NFR-01 | Performance | Concurrent users | At 500 concurrent search users and 50 checkout sessions over 30 minutes, at least 99% of valid requests complete without server errors. |
| NFR-02 | Performance | Large dataset handling | Seed 10,000 departures, 1 million bookings and 10 million seat-leg rows. Indexed PNR lookup completes within 1 second at p95. |
| NFR-03 | Performance | Search latency | For the reference load, origin/destination/date searches return the first 20 results within 2 seconds at p95. |
| NFR-04 | Performance | Seat selection | A two-traveler, four-leg hold commits within 1.5 seconds at p95, excluding client network time. |
| NFR-05 | Performance | Boarding throughput | Two online scanners can process 60 distinct tickets per minute with p95 API response under 1 second. |
| NFR-06 | Performance | Manifest generation | A 60-seat manifest renders within 3 seconds at p95 on the reference dataset. |
| NFR-07 | Availability | Sales service | Proposed monthly availability is 99.9% for search and the inventory transaction API during the pilot. |
| NFR-08 | Availability | Messaging isolation | A 30-minute messaging outage does not prevent confirmation, counter receipts or ticket retrieval. |
| NFR-09 | Reliability | No oversell | In 100 concurrent requests for the same seat and overlapping segment, at most one active claim commits. |
| NFR-10 | Reliability | Group atomicity | Across 50 failures during multi-seat allocation, every request commits all requested legs or zero legs. |
| NFR-11 | Reliability | Late capture | In 50 expired-hold fixtures, exactly zero late captures displace a newer claim. |
| NFR-12 | Reliability | Callback replay | 100 identical verified success callbacks create one captured settlement and one issuance event. |
| NFR-13 | Reliability | Uncertain payment | A provider timeout leaves the reservation pending or expired with a reconcilable payment reference. |
| NFR-14 | Reliability | Cash commit | A failure between recording tender and confirming inventory leaves zero partial counter sales. |
| NFR-15 | Reliability | Scanner replay | In 100 simultaneous duplicate online scans exactly one board is accepted for an eligible ticket. |

9.1 Quality Attribute Requirements

| NFR ID | Category | Attribute | Measurable Requirement Specification |
| --- | --- | --- | --- |
| NFR-16 | Scalability | Peak schedules | Publishing 1,000 departures in a batch completes within 10 minutes while keeping search p95 under 3 seconds. |
| NFR-17 | Scalability | Large reports | A 100,000-row sales report acknowledges a queued job within 2 seconds and completes within 10 minutes on the reference deployment. |
| NFR-18 | Usability | Passenger purchase | At least four of five first-time pilot passengers complete a two-seat mobile purchase within 4 minutes using the fixture provider. |
| NFR-19 | Usability | Assisted sale | Four of five trained agents sell and print one cash ticket within 90 seconds. |
| NFR-20 | Usability | Boarding identity | All pilot crew distinguish wrong-trip, already-boarded and accepted scans in ten fixture scans each. |
| NFR-21 | Accessibility | Seat map parity | Keyboard and screen-reader users can select every sellable seat through an equivalent labeled seat list. |
| NFR-22 | Accessibility | State labels | Free, held, blocked and sold seat states have text equivalents in both locales. |
| NFR-23 | Accessibility | Countdown | Show absolute expiry and remaining time without announcing every second to assistive technology. |
| NFR-24 | Accessibility | Zoom | At 200% browser zoom, all payment and cancellation confirmation controls remain reachable. |
| NFR-25 | Compatibility | Browser matrix | Run search, purchase and retrieval in current supported desktop Chrome and Edge plus mobile Safari and Chrome before release. |
| NFR-26 | Compatibility | Printers | Ticket serial, QR and boarding station remain readable on the pilot A4 and thermal printer templates. |
| NFR-27 | Localization | Khmer text | A native reviewer verifies 20 passenger and station names and both ticket templates before rollout. |
| NFR-28 | Localization | Overnight trips | All midnight-crossing fixtures show the correct local arrival date and origin service date. |
| NFR-29 | Localization | Currency | All dual-currency receipts show amount, currency and rate snapshot independently of later rate changes. |
| NFR-30 | Data | Exact amounts | All 100 fare and refund fixtures reconcile to the configured currency minor unit using decimal arithmetic. |
| NFR-31 | Data | Stop identity | Every sold entitlement resolves to two ordered stop occurrences on the same trip revision. |
| NFR-32 | Data | Inventory equation | For each published sellable leg, free plus held plus sold plus blocked equals physical capacity at a consistent snapshot. |
| NFR-33 | Auditability | Event lineage | Trace 30 sampled refunds back to the original settlement, cancellation or late-capture case, requester and approval. |
| NFR-34 | Privacy | Minimal manifest | The crew manifest contains no payment credentials and no contact details beyond the approved operational fields. |

9.1 Quality Attribute Requirements

| NFR ID | Category | Attribute | Measurable Requirement Specification |
| --- | --- | --- | --- |
| NFR-35 | Operability | Hold expiry backlog | Alert within 5 minutes when expiry processing falls more than 2 minutes behind; authoritative sale checks still reject expired holds. |
| NFR-36 | Operability | Provider queue | Alert on unmatched captures older than the configured 15-minute pilot threshold. |
| NFR-37 | Backup | Recovery point | Demonstrate recovery to within 15 minutes of an agreed outage timestamp in the pilot restore drill. |
| NFR-38 | Backup | Recovery time | Restore operator data and ticket artifacts within 4 hours on a compatible isolated host. |
| NFR-39 | Deployment | Release rehearsal | Complete one upgrade and rollback rehearsal against a production-sized synthetic snapshot before pilot. |
| NFR-40 | Portability | On-premises installation | Install the pinned service set on a clean supported host and complete a cash sale and a connected boarding scan. |
| NFR-41 | Maintainability | Contract evolution | Apply API compatibility checks to search, hold, pay, refund and scan endpoints before releasing a new client. |
| NFR-42 | Maintainability | Schema migrations | Every release includes a tested forward migration and a documented restore point for incompatible schema changes. |
| NFR-43 | Supportability | Correlation | Resolve a passenger-reported PNR to its payment and issuance correlation IDs within 5 minutes without viewing provider secrets. |
| NFR-44 | Privacy | Retention | Apply each approved retention rule to its configured record class; preserve every active legal or finance hold in the disposal drill. |
| NFR-45 | Operability | Dashboard freshness | Display report cutoff and processing lag; flag operational snapshots more than 5 minutes behind. |

### 9.2 Localization

| ID | Requirement |
| --- | --- |
| LOC-01 | Support English and Khmer interface strings, Unicode names, station aliases and ticket templates. |
| LOC-02 | Retain UTC instants, local station zones and origin service date. Default to Asia/Phnom_Penh. |
| LOC-03 | Record USD and KHR as explicit currencies. Price and settle with versioned conversion and rounding rules. |
| LOC-04 | Configure tax by effective date, service and operator. Base examples assume no tax; a 10% sandbox example is illustrative only. |

# 10. Database Design

### 10.1 Data ownership and standard columns

Use UUID internal identifiers plus operator-scoped natural references. Composite foreign keys include tenant ownership wherever one operator record references another. Enforce exactly one of staff ID, passenger account ID, verified guest checkout reference or verified guest booking ID for a session and ordered stop occurrence for an entitlement. Monetary amounts use exact decimals. Freeze the fare, currency, allocated discount, fee refundability, rate, policy version and ticket snapshot at confirmation.

### 10.2 Normalized PostgreSQL Table Specifications

The data dictionary defines 60 tables. Each table lists its standard columns followed by table-specific columns; audit and versioning columns follow the kind definitions in Section 10.1. Composite foreign keys protect operator boundaries. Stop occurrence and trip IDs preserve loop routes and calendar revisions.

#### 10.2.1 operators

Operators for operator identity and access. Module: M01 Operator identity and access. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_code | TEXT | IDX | N | - | Operator code. |
| display_name | TEXT | - | N | - | Display name. |
| default_zone | TEXT | - | N | - | Default zone. |
| sales_enabled | BOOLEAN | - | N | - | Sales enabled. |

#### 10.2.2 staff

Staff for operator identity and access. Module: M01 Operator identity and access. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| email | TEXT | - | N | - | Email. |
| role_code | TEXT | IDX | N | - | Role code. |
| enabled | BOOLEAN | - | N | - | Enabled. |

#### 10.2.3 assignments

Assignments for operator identity and access. Module: M01 Operator identity and access. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| staff_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| station_id | UUID | FK→stations; IDX | N | - | Scoped reference to stations. |
| scope_code | TEXT | IDX | N | - | Scope code. |
| valid_until | TIMESTAMPTZ | - | N | - | Valid until. UTC instant. |
| valid_from | TIMESTAMPTZ | - | N | - | Valid from. UTC instant. |

#### 10.2.4 sessions

Sessions for operator identity and access. Module: M01 Operator identity and access. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| checkout_ref | UUID | UQ | Y | - | Single guest checkout context before a PNR exists; unique while active. |
| guest_booking_id | UUID | FK→bookings | Y | - | Guest booking id. |
| scope_code | TEXT | - | N | - | Scope code. |
| staff_id | UUID | FK→staff; IDX | Y | - | Scoped reference to staff. |
| passenger_id | UUID | FK→accounts; IDX | Y | - | Scoped reference to accounts. |
| token_digest | TEXT | - | N | - | Token digest. |
| expires_at | TIMESTAMPTZ | IDX | N | - | Expires at. UTC instant. |

#### 10.2.5 stations

Stations for stations and route patterns. Module: M02 Stations and route patterns. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| code | TEXT | IDX | N | - | Code. |
| display_name | TEXT | - | N | - | Display name. |
| zone | TEXT | - | N | - | Zone. |
| latitude | NUMERIC(18,4) | - | N | - | Latitude. |
| longitude | NUMERIC(18,4) | - | N | - | Longitude. |

#### 10.2.6 routes

Routes for stations and route patterns. Module: M02 Stations and route patterns. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| route_code | TEXT | IDX | N | - | Route code. |
| revision | INTEGER | - | N | - | Revision. |
| active | BOOLEAN | - | N | - | Active. |

#### 10.2.7 stop_calls

Stop calls for stations and route patterns. Module: M02 Stations and route patterns. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| route_id | UUID | FK→routes; IDX | N | - | Scoped reference to routes. |
| station_id | UUID | FK→stations; IDX | N | - | Scoped reference to stations. |
| ordinal | INTEGER | - | N | - | Ordinal. |
| pickup | BOOLEAN | - | N | - | Pickup. |
| dropoff | BOOLEAN | - | N | - | Dropoff. |

#### 10.2.8 distances

Distances for stations and route patterns. Module: M02 Stations and route patterns. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| start_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| end_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| distance_km | NUMERIC(18,4) | - | N | - | Distance km. |

#### 10.2.9 layouts

Layouts for fleet and seat layouts. Module: M03 Fleet and seat layouts. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| layout_code | TEXT | IDX | N | - | Layout code. |
| revision | INTEGER | - | N | - | Revision. |
| layout_cells | JSONB | - | N | - | Layout cells. |

#### 10.2.10 seats

Seats for fleet and seat layouts. Module: M03 Fleet and seat layouts. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| accessibility_features | JSONB | - | N | - | Accessibility features. |
| layout_id | UUID | FK→layouts; IDX | N | - | Scoped reference to layouts. |
| seat_label | TEXT | - | N | - | Seat label. |
| deck | INTEGER | - | N | - | Deck. |
| row_no | INTEGER | - | N | - | Row no. |
| col_no | INTEGER | - | N | - | Col no. |
| seat_class | TEXT | - | N | - | Seat class. |

#### 10.2.11 vehicles

Vehicles for fleet and seat layouts. Module: M03 Fleet and seat layouts. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| layout_id | UUID | FK→layouts; IDX | N | - | Scoped reference to layouts. |
| fleet_no | TEXT | - | N | - | Fleet no. |
| registration | TEXT | - | N | - | Registration. |
| capacity | INTEGER | - | N | - | Capacity. |
| available | BOOLEAN | - | N | - | Available. |

#### 10.2.12 restrictions

Restrictions for fleet and seat layouts. Module: M03 Fleet and seat layouts. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| state_code | TEXT | IDX | N | - | State code. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| seat_id | UUID | FK→seats; IDX | N | - | Scoped reference to seats. |
| from_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| to_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| reason | TEXT | - | N | - | Reason. |
| approved_by | UUID | FK→staff; IDX | Y | - | Scoped reference to staff. |

#### 10.2.13 calendars

Calendars for timetables and departures. Module: M04 Timetables and departures. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| route_id | UUID | FK→routes; IDX | N | - | Scoped reference to routes. |
| weekdays | TEXT | - | N | - | Weekdays. |
| valid_from | DATE | - | N | - | Valid from. |
| valid_to | DATE | - | N | - | Valid to. |

#### 10.2.14 exceptions

Exceptions for timetables and departures. Module: M04 Timetables and departures. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| calendar_id | UUID | FK→calendars; IDX | N | - | Scoped reference to calendars. |
| service_date | DATE | - | N | - | Service date. |
| operates | BOOLEAN | - | N | - | Operates. |

#### 10.2.15 trips

Trips for timetables and departures. Module: M04 Timetables and departures. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| route_id | UUID | FK→routes; IDX | N | - | Scoped reference to routes. |
| vehicle_id | UUID | FK→vehicles; IDX | N | - | Scoped reference to vehicles. |
| calendar_id | UUID | FK→calendars; IDX | N | - | Scoped reference to calendars. |
| service_date | DATE | - | N | - | Service date. |
| service_code | TEXT | IDX | N | - | Service code. |
| layout_id | UUID | FK→layouts; IDX | N | - | Scoped reference to layouts. |
| scheduled_start | TIMESTAMPTZ | - | N | - | Scheduled start. UTC instant. |
| scheduled_end | TIMESTAMPTZ | - | N | - | Scheduled end. UTC instant. |

#### 10.2.16 trip_calls

Trip calls for timetables and departures. Module: M04 Timetables and departures. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| pickup_local_date | DATE | IDX | N | - | Pickup local date. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| arrival_at | TIMESTAMPTZ | IDX | N | - | Arrival at. UTC instant. |
| departure_at | TIMESTAMPTZ | IDX | N | - | Departure at. UTC instant. |
| revised_departure | TIMESTAMPTZ | - | Y | - | Revised departure. UTC instant. |

#### 10.2.17 fare_rules

Fare rules for fares and quotations. Module: M05 Fares and quotations. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| route_id | UUID | FK→routes; IDX | N | - | Scoped reference to routes. |
| seat_class | TEXT | - | N | - | Seat class. |
| fare | NUMERIC(18,4) | - | N | - | Fare. |
| currency | TEXT | - | N | - | Currency. |
| valid_from | DATE | - | N | - | Valid from. |
| start_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| end_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| priority | INTEGER | - | N | - | Priority. |

#### 10.2.18 promotions

Promotions for fares and quotations. Module: M05 Fares and quotations. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| promo_code | TEXT | IDX | N | - | Promo code. |
| discount | NUMERIC(18,4) | - | N | - | Discount. |
| max_uses | INTEGER | - | N | - | Max uses. |
| valid_to | TIMESTAMPTZ | - | N | - | Valid to. UTC instant. |
| redeemed_count | INTEGER | - | N | - | Redeemed count. |

#### 10.2.19 fee_rules

Fee rules for fares and quotations. Module: M05 Fares and quotations. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| fee | NUMERIC(18,4) | - | N | - | Fee. |
| fee_basis | TEXT | - | N | - | Fee basis. |
| refundable | BOOLEAN | - | N | - | Refundable. |

#### 10.2.20 quotes

Quotes for fares and quotations. Module: M05 Fares and quotations. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| fare_breakdown | JSONB | - | N | - | Fare breakdown. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| from_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| to_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| amount | NUMERIC(18,4) | - | N | - | Amount. |
| currency | TEXT | - | N | - | Currency. |
| expires_at | TIMESTAMPTZ | IDX | N | - | Expires at. UTC instant. |
| snapshot | JSONB | - | N | - | Snapshot. |

#### 10.2.21 leg_inventory

Leg inventory for availability and seat holds. Module: M06 Availability and seat holds. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| seat_id | UUID | FK→seats; IDX | N | - | Scoped reference to seats. |
| leg_no | INTEGER | - | N | - | Leg no. |
| state_code | TEXT | IDX | N | - | State code. |
| version | INTEGER | - | N | - | Version. |
| hold_id | UUID | FK→holds; IDX | Y | - | Scoped reference to holds. |
| booking_item_id | UUID | FK→booking_items; IDX | Y | - | Scoped reference to booking items. |

#### 10.2.22 holds

Holds for availability and seat holds. Module: M06 Availability and seat holds. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| quote_id | UUID | FK→quotes; IDX | N | - | Scoped reference to quotes. |
| owner_ref | TEXT | IDX | N | - | Owner ref. |
| expires_at | TIMESTAMPTZ | IDX | N | - | Expires at. UTC instant. |
| owner_kind | TEXT | - | N | - | Owner kind. |
| released_at | TIMESTAMPTZ | IDX | Y | - | Released at. UTC instant. |

#### 10.2.23 hold_items

Hold items for availability and seat holds. Module: M06 Availability and seat holds. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| hold_id | UUID | FK→holds; IDX | N | - | Scoped reference to holds. |
| seat_id | UUID | FK→seats; IDX | N | - | Scoped reference to seats. |
| from_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| to_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| traveler_ref | TEXT | IDX | N | - | Traveler ref. |

#### 10.2.24 inventory_events

Inventory events for availability and seat holds. Module: M06 Availability and seat holds. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| hold_id | UUID | FK→holds; IDX | Y | - | Scoped reference to holds. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| seat_id | UUID | FK→seats; IDX | N | - | Scoped reference to seats. |
| event_code | TEXT | IDX | N | - | Event code. |
| occurred_at | TIMESTAMPTZ | IDX | N | - | Occurred at. UTC instant. |
| leg_no | INTEGER | - | N | - | Leg no. |

#### 10.2.25 accounts

Accounts for passenger identity and contact. Module: M07 Passenger identity and contact. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| email | TEXT | - | N | - | Email. |
| locale | TEXT | - | N | - | Locale. |
| verified_at | TIMESTAMPTZ | IDX | Y | - | Verified at. UTC instant. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |

#### 10.2.26 travelers

Travelers for passenger identity and contact. Module: M07 Passenger identity and contact. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| name_display | TEXT | - | N | - | Name display. |
| category | TEXT | - | N | - | Category. |
| assistance_code | TEXT | IDX | Y | - | Assistance code. |

#### 10.2.27 contacts

Contacts for passenger identity and contact. Module: M07 Passenger identity and contact. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| contact_value | TEXT | - | N | - | Contact value. |
| channel | TEXT | - | N | - | Channel. |
| purpose | TEXT | - | N | - | Purpose. |
| verified_at | TIMESTAMPTZ | IDX | Y | - | Verified at. UTC instant. |

#### 10.2.28 preferences

Preferences for passenger identity and contact. Module: M07 Passenger identity and contact. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| account_id | UUID | FK→accounts; IDX | N | - | Scoped reference to accounts. |
| purpose | TEXT | - | N | - | Purpose. |
| channel | TEXT | - | N | - | Channel. |
| allowed | BOOLEAN | - | N | - | Allowed. |
| changed_at | TIMESTAMPTZ | IDX | N | - | Changed at. UTC instant. |

#### 10.2.29 bookings

Bookings for reservations and sales channels. Module: M08 Reservations and sales channels. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| origin_service_date | DATE | IDX | N | - | Origin service date. |
| hold_id | UUID | FK→holds; IDX | N | - | Scoped reference to holds. |
| quote_id | UUID | FK→quotes; IDX | N | - | Scoped reference to quotes. |
| pnr | TEXT | - | N | - | Pnr. |
| currency | TEXT | - | N | - | Currency. |
| total | NUMERIC(18,4) | - | N | - | Total. |
| channel | TEXT | - | N | - | Channel. |
| contact_id | UUID | FK→contacts; IDX | Y | - | Scoped reference to contacts. |
| policy_id | UUID | FK→policies; IDX | N | - | Scoped reference to policies. |
| purchased_at | TIMESTAMPTZ | IDX | Y | - | Purchased at. UTC instant. |

#### 10.2.30 booking_items

Booking items for reservations and sales channels. Module: M08 Reservations and sales channels. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| traveler_id | UUID | FK→travelers; IDX | N | - | Scoped reference to travelers. |
| seat_id | UUID | FK→seats; IDX | N | - | Scoped reference to seats. |
| from_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| to_call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| fare | NUMERIC(18,4) | - | N | - | Fare. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| policy_id | UUID | FK→policies; IDX | N | - | Scoped reference to policies. |

#### 10.2.31 counter_sales

Counter sales for reservations and sales channels. Module: M08 Reservations and sales channels. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| shift_id | UUID | FK→shifts; IDX | N | - | Scoped reference to shifts. |
| agent_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| tender_type | TEXT | - | N | - | Tender type. |

#### 10.2.32 booking_events

Booking events for reservations and sales channels. Module: M08 Reservations and sales channels. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| delivery_state | TEXT | IDX | Y | - | Delivery state. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| event_code | TEXT | IDX | N | - | Event code. |
| actor_ref | TEXT | IDX | N | - | Actor ref. |
| occurred_at | TIMESTAMPTZ | IDX | N | - | Occurred at. UTC instant. |
| operation_key | TEXT | - | N | - | Operation key. |

#### 10.2.33 payment_intents

Payment intents for payments and reconciliation. Module: M09 Payments and reconciliation. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| booking_id | UUID | FK→bookings; IDX | N | - | Scoped reference to bookings. |
| amount | NUMERIC(18,4) | - | N | - | Amount. |
| currency | TEXT | - | N | - | Currency. |
| provider_ref | TEXT | IDX | N | - | Provider ref. |
| operation_key | TEXT | - | N | - | Operation key. |
| tender_code | TEXT | IDX | N | - | Tender code. |

#### 10.2.34 provider_events

Provider events for payments and reconciliation. Module: M09 Payments and reconciliation. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| intent_id | UUID | FK→payment_intents; IDX | N | - | Scoped reference to payment intents. |
| provider_event_ref | TEXT | IDX | N | - | Provider event ref. |
| payload_digest | TEXT | - | N | - | Payload digest. |
| received_at | TIMESTAMPTZ | IDX | N | - | Received at. UTC instant. |

#### 10.2.35 settlements

Settlements for payments and reconciliation. Module: M09 Payments and reconciliation. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| intent_id | UUID | FK→payment_intents; IDX | N | - | Scoped reference to payment intents. |
| amount | NUMERIC(18,4) | - | N | - | Amount. |
| currency | TEXT | - | N | - | Currency. |
| captured_at | TIMESTAMPTZ | IDX | N | - | Captured at. UTC instant. |
| tender_currency | TEXT | - | N | - | Tender currency. |
| tender_amount | NUMERIC(18,4) | - | N | - | Tender amount. |
| rate_snapshot | NUMERIC(18,8) | - | N | - | Rate snapshot. |

#### 10.2.36 reconciliation_cases

Reconciliation cases for payments and reconciliation. Module: M09 Payments and reconciliation. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| provider_event_id | UUID | FK→provider_events | Y | - | Provider event id. |
| settlement_id | UUID | FK→settlements; IDX | Y | - | Scoped reference to settlements. |
| reason_code | TEXT | IDX | N | - | Reason code. |
| owner_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| resolution_code | TEXT | IDX | Y | - | Resolution code. |
| evidence_ref | TEXT | IDX | Y | - | Evidence ref. |

#### 10.2.37 tickets

Tickets for ticket issue and verification. Module: M10 Ticket issue and verification. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| item_id | UUID | FK→booking_items; IDX | N | - | Scoped reference to booking items. |
| serial | TEXT | - | N | - | Serial. |
| revision | INTEGER | - | N | - | Revision. |
| issued_at | TIMESTAMPTZ | IDX | N | - | Issued at. UTC instant. |
| snapshot | JSONB | - | N | - | Snapshot. |

#### 10.2.38 ticket_tokens

Ticket tokens for ticket issue and verification. Module: M10 Ticket issue and verification. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| ticket_id | UUID | FK→tickets; IDX | N | - | Scoped reference to tickets. |
| token_digest | TEXT | - | N | - | Token digest. |
| valid_until | TIMESTAMPTZ | - | N | - | Valid until. UTC instant. |

#### 10.2.39 artifacts

Artifacts for ticket issue and verification. Module: M10 Ticket issue and verification. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| ticket_id | UUID | FK→tickets; IDX | N | - | Scoped reference to tickets. |
| locale | TEXT | - | N | - | Locale. |
| object_key | TEXT | - | N | - | Object key. |
| content_digest | TEXT | - | N | - | Content digest. |
| snapshot | JSONB | - | N | - | Snapshot. |

#### 10.2.40 delivery_attempts

Delivery attempts for ticket issue and verification. Module: M10 Ticket issue and verification. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| ticket_id | UUID | FK→tickets; IDX | N | - | Scoped reference to tickets. |
| channel | TEXT | - | N | - | Channel. |
| outcome | TEXT | - | N | - | Outcome. |
| provider_ref | TEXT | IDX | Y | - | Provider ref. |

#### 10.2.41 policies

Policies for cancellation and exchange. Module: M11 Cancellation and exchange. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| version | INTEGER | - | N | - | Version. |
| cutoff_minutes | INTEGER | - | N | - | Cutoff minutes. |
| penalty | NUMERIC(18,4) | - | N | - | Penalty. |

#### 10.2.42 cancellations

Cancellations for cancellation and exchange. Module: M11 Cancellation and exchange. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| item_id | UUID | FK→booking_items; IDX | N | - | Scoped reference to booking items. |
| policy_id | UUID | FK→policies; IDX | N | - | Scoped reference to policies. |
| reason_code | TEXT | IDX | N | - | Reason code. |
| requested_at | TIMESTAMPTZ | IDX | N | - | Requested at. UTC instant. |
| penalty | NUMERIC(18,4) | - | N | - | Penalty. |

#### 10.2.43 exchanges

Exchanges for cancellation and exchange. Module: M11 Cancellation and exchange. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| old_item_id | UUID | FK→booking_items; IDX | N | - | Scoped reference to booking items. |
| new_hold_id | UUID | FK→holds; IDX | N | - | Scoped reference to holds. |
| fare_delta | NUMERIC(18,4) | - | N | - | Fare delta. |
| operation_key | TEXT | - | N | - | Operation key. |

#### 10.2.44 refunds

Refunds for cancellation and exchange. Module: M11 Cancellation and exchange. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| idempotency_digest | TEXT | - | N | - | Idempotency digest. |
| cancel_id | UUID | FK→cancellations; IDX | Y | - | Scoped reference to cancellations. |
| settlement_id | UUID | FK→settlements; IDX | N | - | Scoped reference to settlements. |
| amount | NUMERIC(18,4) | - | N | - | Amount. |
| provider_ref | TEXT | IDX | Y | - | Provider ref. |
| operation_key | TEXT | - | N | - | Operation key. |
| requested_by | UUID | FK→staff; IDX | Y | - | Scoped reference to staff. |
| approved_by | UUID | FK→staff; IDX | Y | - | Scoped reference to staff. |
| currency | TEXT | - | N | - | Currency. |

#### 10.2.45 manifests

Manifests for boarding and manifests. Module: M12 Boarding and manifests. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| revision | INTEGER | - | N | - | Revision. |
| generated_at | TIMESTAMPTZ | IDX | N | - | Generated at. UTC instant. |
| entries | JSONB | - | N | - | Entries. |

#### 10.2.46 device_assignments

Device assignments for boarding and manifests. Module: M12 Boarding and manifests. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| device_code | TEXT | IDX | N | - | Device code. |
| staff_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| expires_at | TIMESTAMPTZ | IDX | N | - | Expires at. UTC instant. |

#### 10.2.47 scans

Scans for boarding and manifests. Module: M12 Boarding and manifests. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| device_assignment_id | UUID | FK→device_assignments | N | - | Device assignment id. |
| ticket_id | UUID | FK→tickets; IDX | N | - | Scoped reference to tickets. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| call_id | UUID | FK→stop_calls; IDX | N | - | Scoped reference to stop calls. |
| scanned_at | TIMESTAMPTZ | IDX | N | - | Scanned at. UTC instant. |
| outcome_code | TEXT | IDX | N | - | Outcome code. |

#### 10.2.48 boarding_events

Boarding events for boarding and manifests. Module: M12 Boarding and manifests. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| ticket_id | UUID | FK→tickets; IDX | N | - | Scoped reference to tickets. |
| event_code | TEXT | IDX | N | - | Event code. |
| actor_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| reason_code | TEXT | IDX | Y | - | Reason code. |

#### 10.2.49 incidents

Incidents for disruptions and vehicle changes. Module: M13 Disruptions and vehicle changes. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| incident_type | TEXT | - | N | - | Incident type. |
| opened_at | TIMESTAMPTZ | IDX | N | - | Opened at. UTC instant. |
| note | TEXT | - | N | - | Note. |

#### 10.2.50 swaps

Swaps for disruptions and vehicle changes. Module: M13 Disruptions and vehicle changes. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| trip_id | UUID | FK→trips; IDX | N | - | Scoped reference to trips. |
| old_vehicle_id | UUID | FK→vehicles; IDX | N | - | Scoped reference to vehicles. |
| new_vehicle_id | UUID | FK→vehicles; IDX | N | - | Scoped reference to vehicles. |
| initiated_at | TIMESTAMPTZ | IDX | N | - | Initiated at. UTC instant. |

#### 10.2.51 reaccommodations

Reaccommodations for disruptions and vehicle changes. Module: M13 Disruptions and vehicle changes. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| item_id | UUID | FK→booking_items; IDX | N | - | Scoped reference to booking items. |
| incident_id | UUID | FK→incidents; IDX | N | - | Scoped reference to incidents. |
| alternate_trip_id | UUID | FK→trips; IDX | Y | - | Scoped reference to trips. |
| outcome_code | TEXT | IDX | N | - | Outcome code. |
| replacement_item_id | UUID | FK→booking_items; IDX | Y | - | Scoped reference to booking items. |

#### 10.2.52 notices

Notices for disruptions and vehicle changes. Module: M13 Disruptions and vehicle changes. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| incident_id | UUID | FK→incidents; IDX | N | - | Scoped reference to incidents. |
| audience_code | TEXT | IDX | N | - | Audience code. |
| locale | TEXT | - | N | - | Locale. |
| message_text | TEXT | - | N | - | Message text. |

#### 10.2.53 shifts

Shifts for cash shifts and accounting export. Module: M14 Cash shifts and accounting export. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| station_id | UUID | FK→stations; IDX | N | - | Scoped reference to stations. |
| cashier_id | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| opening_float | NUMERIC(18,4) | - | N | - | Opening float. |
| currency | TEXT | - | N | - | Currency. |
| till_code | TEXT | IDX | N | - | Till code. |

#### 10.2.54 cash_movements

Cash movements for cash shifts and accounting export. Module: M14 Cash shifts and accounting export. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| shift_id | UUID | FK→shifts; IDX | N | - | Scoped reference to shifts. |
| booking_id | UUID | FK→bookings; IDX | Y | - | Scoped reference to bookings. |
| amount | NUMERIC(18,4) | - | N | - | Amount. |
| movement_type | TEXT | - | N | - | Movement type. |
| reversal_of | UUID | FK→cash_movements; IDX | Y | - | Scoped reference to cash movements. |

#### 10.2.55 closings

Closings for cash shifts and accounting export. Module: M14 Cash shifts and accounting export. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| shift_id | UUID | FK→shifts; IDX | N | - | Scoped reference to shifts. |
| counted | NUMERIC(18,4) | - | N | - | Counted. |
| expected | NUMERIC(18,4) | - | N | - | Expected. |
| variance | NUMERIC(18,4) | - | N | - | Variance. |
| reviewed_by | UUID | FK→staff; IDX | Y | - | Scoped reference to staff. |

#### 10.2.56 journal_exports

Journal exports for cash shifts and accounting export. Module: M14 Cash shifts and accounting export. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| settlement_id | UUID | FK→settlements; IDX | Y | - | Scoped reference to settlements. |
| event_ref | TEXT | IDX | N | - | Event ref. |
| debit | NUMERIC(18,4) | - | N | - | Debit. |
| credit | NUMERIC(18,4) | - | N | - | Credit. |
| currency | TEXT | - | N | - | Currency. |
| account_code | TEXT | IDX | N | - | Account code. |

#### 10.2.57 audit_events

Audit events for audit, reporting and service messages. Module: M15 Audit, reporting and service messages. Kind: ledger.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "ledger": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; immutable event.. |
| actor_ref | TEXT | IDX | N | - | Actor ref. |
| event_type | TEXT | - | N | - | Event type. |
| target_ref | TEXT | IDX | N | - | Target ref. |
| occurred_at | TIMESTAMPTZ | IDX | N | - | Occurred at. UTC instant. |
| reason_text | TEXT | - | Y | - | Reason text. |

#### 10.2.58 report_runs

Report runs for audit, reporting and service messages. Module: M15 Audit, reporting and service messages. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| requested_by | UUID | FK→staff; IDX | N | - | Scoped reference to staff. |
| report_code | TEXT | IDX | N | - | Report code. |
| filters | JSONB | - | N | - | Filters. |
| cutoff_at | TIMESTAMPTZ | IDX | N | - | Cutoff at. UTC instant. |
| export_object_key | TEXT | - | Y | - | Export object key. |

#### 10.2.59 messages

Messages for audit, reporting and service messages. Module: M15 Audit, reporting and service messages. Kind: master.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "master": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version.. |
| booking_id | UUID | FK→bookings; IDX | Y | - | Scoped reference to bookings. |
| purpose_code | TEXT | IDX | N | - | Purpose code. |
| channel | TEXT | - | N | - | Channel. |
| operation_key | TEXT | - | N | - | Operation key. |
| delivery_state | TEXT | - | N | - | Delivery state. |

#### 10.2.60 imports

Imports for audit, reporting and service messages. Module: M15 Audit, reporting and service messages. Kind: doc. Status transitions: Appendix H.

| Column Name | Data Type | Key / Index | Nullable | Default | Description and Constraints |
| --- | --- | --- | --- | --- | --- |
| (standard columns) | per Section 10.1 | PK / FK / RLS | N | — | Kind "doc": UUID id; tenant ownership (operator root uses its own ID); created_at and actor reference; updated_at and row_version. Document number and constrained status.. |
| operator_id | UUID | FK→operators; IDX | N | - | Scoped reference to operators. |
| source_digest | TEXT | - | N | - | Source digest. |
| row_count | INTEGER | - | N | - | Row count. |
| errors | INTEGER | - | N | - | Errors. |
| source_rows | JSONB | - | N | - | Source rows. |

### 10.3 Consistency constraints and indexes

Index trips by operator, service date and route revision, trip calls by trip and ordinal, PNR by operator and locator, and captures by merchant and provider reference. Unique keys include trip/seat/leg, provider/event ID, merchant/capture reference, booking/operation key and active ticket/entitlement. Use a stable sort for seat-leg locks. Counters and web checkout acquire exactly the same rows.

A booking is created pending with its hold. Attach passenger details and booking items within the same scoped checkout. Only verified cash or provider settlement may transition it to confirmed. A worker retry resolves by business event key.

### 10.4 Transaction algorithm

At [a,b), lock each selected seat for ordinals a through b−1 in a stable order, validate the trip layout revision, clear only expired claims owned by the expected hold, and commit every claim or none. Use the database clock. For confirmation lock the booking, hold and claims, compare capture and quote, and check expiry at decision time. Persist the settlement once, then either convert live claims or open an unapplied-receipt case. Use uniquely keyed booking_events as the durable issuance outbox and messages as the delivery outbox. Insert both in the same committing transaction.

# 11. Entity Relationship Diagram (ERD)

The ERDs are generated from the foreign keys of the data dictionary, so cardinalities always match Section 10.2: ||--o{ mandatory parent with zero or more children; |o--o{ optional parent; ||--|{ header with one or more lines. Standard ownership references (tenant, branch, created_by) are omitted from the drawings for legibility. The first diagram is a conceptual overview of core entities; the following diagrams cover each functional area.

### 11.1 Conceptual Overview

Conceptual ERD of core entities

### 11.2 Operator identity and access

ERD — Operator identity and access

### 11.3 Stations and route patterns

ERD — Stations and route patterns

### 11.4 Fleet and seat layouts

ERD — Fleet and seat layouts

### 11.5 Timetables and departures

ERD — Timetables and departures

### 11.6 Fares and quotations

ERD — Fares and quotations

Tables in this area without foreign-key relationships to other tables of the area (they relate only through standard ownership columns such as tenant_id or created_by): promotions.

### 11.7 Availability and seat holds

ERD — Availability and seat holds

### 11.8 Passenger identity and contact

ERD — Passenger identity and contact

### 11.9 Reservations and sales channels

ERD — Reservations and sales channels

### 11.10 Payments and reconciliation

ERD — Payments and reconciliation

### 11.11 Ticket issue and verification

ERD — Ticket issue and verification

### 11.12 Cancellation and exchange

ERD — Cancellation and exchange

### 11.13 Boarding and manifests

ERD — Boarding and manifests

### 11.14 Disruptions and vehicle changes

ERD — Disruptions and vehicle changes

### 11.15 Cash shifts and accounting export

ERD — Cash shifts and accounting export

### 11.16 Audit, reporting and service messages

ERD — Audit, reporting and service messages

Tables in this area without foreign-key relationships to other tables of the area (they relate only through standard ownership columns such as tenant_id or created_by): audit_events.

# 12. System Architecture

Three-tier architecture with modular monolith backend

### 12.1 Passenger and station interfaces

Next.js, TypeScript, Tailwind CSS and shadcn/ui provide a localized passenger journey and role-based station UI. Browser countdowns are advisory. On return from the PSP, display the server's confirmed or pending state and offer retrieval when final.

### 12.2 Reservation services

FastAPI, Pydantic and SQLAlchemy 2 implement bounded modules for timetable, pricing, inventory, sale, payment and boarding. Transport adapters normalize external payment events. Successful browser redirects alone cannot confirm a booking.

### 12.3 Data and cache

PostgreSQL with row-level security holds allocations and financial evidence. Redis accelerates public queries and coordinates background jobs. S3-compatible private storage holds PDFs and exports. Cache eviction cannot release a seat.

### 12.4 Asynchronous work

Write outbox events in the originating transaction, use stable consumer keys and record the last acknowledged outcome. When a provider response is uncertain, reconcile with the original provider reference before resubmitting a capture or refund.

### 12.5 Deployment

Terminate TLS at ingress; keep data services private. Run migrations once per deployment. A readiness check covers the database, required signing/verification material and job connectivity. Rehearse the release with a group hold, payment replay and duplicate scan.

Docker deployment architecture

Authentication flow. The sequence below shows login, MFA and token use; see the identity and access requirements in Section 7 and Section 19.

Authentication and token sequence

Confirmation consumes the hold and creates the ticket issuance event in one database transaction.

Settlement decision

# 13. System Workflows

This section specifies 12 end-to-end business workflows. Each workflow lists actors, preconditions, trigger, main and alternative flows, exceptions, document statuses, approval gates, database changes, accounting impact, related functional requirements, audit requirements and acceptance criteria. Diagrams are provided for the critical workflows; document state machines are in Appendix H.

### 13.1 WF-01 Search to boarding

| Element | Specification |
| --- | --- |
| Actors | Passenger, payment worker, crew |
| Preconditions | Published T01 has two contiguous available seats and an active fare |
| Trigger | Passenger searches PP to SR for two travelers |
| Main flow | (1) Choose stops and service date (2) Select 04A and 04B (3) Acquire both seats on both legs (4) Review USD 24 total (5) Authorize payment (6) Consume hold, issue two tickets and queue delivery (7) Scan the current ticket at pickup |
| Alternative flows | (A1) A verified guest can complete checkout |
| Exceptions | (E1) Late capture enters reconciliation and cannot issue a ticket |
| Document statuses | trips: draft → published → boarding → departed → completed; published → cancelled; holds: active → consumed; active → expired; active → released; payment_intents: pending → captured; pending → failed; pending → cancelled; tickets: issued → boarded; issued → superseded; issued → void |
| Approval gates | Late capture enters reconciliation and cannot issue a ticket |
| Database changes | trips, holds, quotes, payment_intents, tickets, scans |
| Seat and settlement effect | Four seat-legs confirmed, USD 24 captured |
| Related functional requirements | FR-029, FR-041, FR-043, FR-046, FR-069, FR-077, FR-099 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Four seat-legs confirmed, USD 24 captured. Late capture enters reconciliation and cannot issue a ticket. |

### 13.2 WF-02 Publish a timetable

| Element | Specification |
| --- | --- |
| Actors | Planner |
| Preconditions | Validated route revision, calendar and layout exist |
| Trigger | Planner stages next month's timetable |
| Main flow | (1) Apply exceptions (2) Materialize service dates (3) Check monotonic instants (4) Check vehicle conflicts (5) Publish search projection |
| Alternative flows | (A1) A trip crossing midnight keeps its origin service date |
| Exceptions | (E1) Conflicting vehicle intervals prevent publication |
| Document statuses | trips: draft → published → boarding → departed → completed; published → cancelled |
| Approval gates | Conflicting vehicle intervals prevent publication |
| Database changes | routes, calendars, trips, trip_calls |
| Seat and settlement effect | Allocate physical seat-leg inventory once per published trip |
| Related functional requirements | FR-011, FR-025, FR-029, FR-031 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Allocate physical seat-leg inventory once per published trip. Conflicting vehicle intervals prevent publication. |

### 13.3 WF-03 Acquire a group hold

| Element | Specification |
| --- | --- |
| Actors | Passenger, inventory worker |
| Preconditions | A current quote and a verified checkout session exist |
| Trigger | Passenger selects two seats |
| Main flow | (1) Expand each range (2) Lock rows in seat and leg order (3) Reconcile expired owners (4) Write all claims and common expiry (5) Return hold ID |
| Alternative flows | (A1) Adjacent nonoverlapping segments may reuse one seat |
| Exceptions | (E1) A single occupied leg rolls back the entire request |
| Document statuses | holds: active → consumed; active → expired; active → released |
| Approval gates | A single occupied leg rolls back the entire request |
| Database changes | quotes, holds, hold_items, leg_inventory |
| Seat and settlement effect | No funds captured while seats are held |
| Related functional requirements | FR-041, FR-043, FR-044, FR-045, FR-046, FR-048, FR-049 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | No funds captured while seats are held. A single occupied leg rolls back the entire request. |

### 13.4 WF-04 Handle a late capture

| Element | Specification |
| --- | --- |
| Actors | Payment worker, finance officer |
| Preconditions | Original hold expired and inventory may have been resold |
| Trigger | Verified provider success arrives late |
| Main flow | (1) Persist unique callback (2) Verify merchant, amount and currency (3) Record captured funds (4) Open unresolved case (5) Request approved refund or obtain explicit rebooking authorization |
| Alternative flows | (A1) An identical callback returns the previous outcome |
| Exceptions | (E1) A screenshot cannot authorize a ticket or a refund |
| Document statuses | reconciliation_cases: open → investigating → resolved; refunds: requested → approved → submitted → paid; requested → rejected; submitted → reconciliation |
| Approval gates | A screenshot cannot authorize a ticket or a refund |
| Database changes | provider_events, settlements, reconciliation_cases, refunds |
| Seat and settlement effect | Record liability; preserve the later passenger's inventory |
| Related functional requirements | FR-071, FR-073, FR-075, FR-092 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Record liability; preserve the later passenger's inventory. A screenshot cannot authorize a ticket or a refund. |

### 13.5 WF-05 Sell at a station counter

| Element | Specification |
| --- | --- |
| Actors | Agent, passenger |
| Preconditions | An assigned agent has an open shift in the tender currency |
| Trigger | Passenger tenders cash |
| Main flow | (1) Search trip (2) Acquire shared inventory (3) Review fare (4) Count and post cash (5) Confirm and print receipt and ticket |
| Alternative flows | (A1) A passenger can retrieve a digital copy later |
| Exceptions | (E1) A shift closed before commit blocks the cash sale |
| Document statuses | holds: active → consumed; active → expired; active → released; shifts: open → counted → closed; tickets: issued → boarded; issued → superseded; issued → void |
| Approval gates | A shift closed before commit blocks the cash sale |
| Database changes | counter_sales, holds, shifts, cash_movements, tickets |
| Seat and settlement effect | Cash movement and confirmation commit together |
| Related functional requirements | FR-046, FR-065, FR-077, FR-112, FR-114 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Cash movement and confirmation commit together. A shift closed before commit blocks the cash sale. |

### 13.6 WF-06 Cancel one traveler

| Element | Specification |
| --- | --- |
| Actors | Passenger or customer support, finance officer |
| Preconditions | Two confirmed travelers paid USD 24 under the fixture policy |
| Trigger | Passenger selects one unboarded traveler |
| Main flow | (1) Verify retrieval challenge (2) Show eligible USD 11 fare and USD 2 penalty (3) Accept USD 9 refund (4) Void one ticket and release its legs (5) Submit refund with stable key |
| Alternative flows | (A1) Retain other traveler and nonrefundable group fee |
| Exceptions | (E1) A boarded item fails cancellation at the transaction boundary |
| Document statuses | refunds: requested → approved → submitted → paid; requested → rejected; submitted → reconciliation; tickets: issued → boarded; issued → superseded; issued → void |
| Approval gates | A boarded item fails cancellation at the transaction boundary |
| Database changes | cancellations, refunds, tickets, booking_items |
| Seat and settlement effect | Release one traveler's two legs; refund USD 9 |
| Related functional requirements | FR-063, FR-064, FR-077, FR-088, FR-092 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Release one traveler's two legs; refund USD 9. A boarded item fails cancellation at the transaction boundary. |

### 13.7 WF-07 Exchange a ticket

| Element | Specification |
| --- | --- |
| Actors | Support, passenger |
| Preconditions | Original ticket is valid and unboarded |
| Trigger | Traveler selects another departure |
| Main flow | (1) Quote replacement (2) Secure its inventory (3) Settle a positive fare difference if applicable (4) Atomically supersede old ticket and activate new entitlement (5) Notify traveler |
| Alternative flows | (A1) If a replacement is cheaper, apply the accepted refund policy |
| Exceptions | (E1) On replacement failure retain original ticket and reconcile extra funds |
| Document statuses | exchanges: proposed → secured → committed; proposed → aborted; secured → aborted; holds: active → consumed; active → expired; active → released; payment_intents: pending → captured; pending → failed; pending → cancelled; tickets: issued → boarded; issued → superseded; issued → void |
| Approval gates | On replacement failure retain original ticket and reconcile extra funds |
| Database changes | exchanges, holds, payment_intents, tickets |
| Seat and settlement effect | Only a successful exchange frees original seat-legs |
| Related functional requirements | FR-046, FR-069, FR-077, FR-090 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Only a successful exchange frees original seat-legs. On replacement failure retain original ticket and reconcile extra funds. |

### 13.8 WF-08 Board a departure

| Element | Specification |
| --- | --- |
| Actors | Crew, supervisor |
| Preconditions | Authenticated device assigned to T01 and pickup PP |
| Trigger | Crew reads QR or starts manual lookup |
| Main flow | (1) Check current token and trip (2) Validate pickup and revision (3) Lock entitlement (4) Record accepted scan (5) Update manifest and return boarding result |
| Alternative flows | (A1) Supervisor may record a reasoned correction |
| Exceptions | (E1) Duplicate or wrong-trip scans record a denial without boarding |
| Document statuses | Append a dated operational event. |
| Approval gates | Duplicate or wrong-trip scans record a denial without boarding |
| Database changes | manifests, device_assignments, scans, boarding_events |
| Seat and settlement effect | No new sale or refund arises on scan |
| Related functional requirements | FR-095, FR-097, FR-099, FR-101, FR-103 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | No new sale or refund arises on scan. Duplicate or wrong-trip scans record a denial without boarding. |

### 13.9 WF-09 Swap a vehicle

| Element | Specification |
| --- | --- |
| Actors | Dispatcher, station supervisor |
| Preconditions | A published departure has sold seats |
| Trigger | Operator replaces V17 with a smaller vehicle |
| Main flow | (1) Freeze sales (2) Compare sold attributes with replacement layout (3) Reserve compatible seats (4) Resolve unmatched travelers (5) Publish new seat and ticket revisions (6) Resume selling |
| Alternative flows | (A1) Offer alternatives or a refund to displaced travelers |
| Exceptions | (E1) An unresolved sold entitlement blocks silent remapping |
| Document statuses | swaps: draft → frozen → committed; frozen → aborted; tickets: issued → boarded; issued → superseded; issued → void |
| Approval gates | An unresolved sold entitlement blocks silent remapping |
| Database changes | swaps, restrictions, reaccommodations, tickets |
| Seat and settlement effect | Reconcile sold and blocked legs before release |
| Related functional requirements | FR-023, FR-077, FR-106, FR-108 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Reconcile sold and blocked legs before release. An unresolved sold entitlement blocks silent remapping. |

### 13.10 WF-10 Handle a disruption

| Element | Specification |
| --- | --- |
| Actors | Dispatcher, customer support |
| Preconditions | T01 is delayed or cancelled |
| Trigger | Operations records an incident |
| Main flow | (1) Select affected calls (2) Record original and revised time (3) Restrict new sales when cancelled (4) Contact active travelers (5) Track each alternative or refund outcome |
| Alternative flows | (A1) A delay can preserve the original ticket |
| Exceptions | (E1) Failure to send a notification leaves an open delivery task |
| Document statuses | incidents: open → resolved |
| Approval gates | Failure to send a notification leaves an open delivery task |
| Database changes | incidents, notices, reaccommodations, messages |
| Seat and settlement effect | Retain original financial event and post later adjustments separately |
| Related functional requirements | FR-104, FR-108, FR-110, FR-124 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Retain original financial event and post later adjustments separately. Failure to send a notification leaves an open delivery task. |

### 13.11 WF-11 Reconcile and close a till

| Element | Specification |
| --- | --- |
| Actors | Cashier, station supervisor, finance officer |
| Preconditions | An open USD shift has posted receipts and payouts |
| Trigger | Cashier requests close |
| Main flow | (1) Freeze shift posting (2) Count drawer (3) Compute expected cash (4) Record variance (5) Obtain independent disposition (6) Export referenced events |
| Alternative flows | (A1) Repeat close retrieval without adding journal entries |
| Exceptions | (E1) A nonzero unexplained variance remains flagged |
| Document statuses | shifts: open → counted → closed |
| Approval gates | A nonzero unexplained variance remains flagged |
| Database changes | shifts, cash_movements, closings, journal_exports |
| Seat and settlement effect | USD 20 plus USD 24 less USD 9 equals USD 35 expected |
| Related functional requirements | FR-112, FR-114, FR-116, FR-118 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | USD 20 plus USD 24 less USD 9 equals USD 35 expected. A nonzero unexplained variance remains flagged. |

### 13.12 WF-12 Import a route revision

| Element | Specification |
| --- | --- |
| Actors | Operator administrator, planner |
| Preconditions | A source file has a digest and stable operator-scoped keys |
| Trigger | Planner requests a timetable import |
| Main flow | (1) Stage rows (2) Validate station and layout references (3) Compare counts (4) Preview changes to future trips (5) Commit approved batch |
| Alternative flows | (A1) Skip records already mapped to identical source content |
| Exceptions | (E1) A changed sold departure requires a disruption process |
| Document statuses | imports: staged → validated → committed; staged → rejected; trips: draft → published → boarding → departed → completed; published → cancelled |
| Approval gates | A changed sold departure requires a disruption process |
| Database changes | imports, routes, stop_calls, trips |
| Seat and settlement effect | Draft import creates zero sellable inventory |
| Related functional requirements | FR-011, FR-013, FR-029, FR-126 |
| Audit requirements | Record operator, journey reference, event key, actor and committed outcome. |
| Acceptance criteria | Draft import creates zero sellable inventory. A changed sold departure requires a disruption process. |

# 14. User Interface Requirements

Next.js, TypeScript, Tailwind CSS and shadcn/ui support a mobile passenger journey and desktop station operations. Every screen in this section maps to authorized backend endpoints (Section 14.4); controls for actions the user is not permitted to perform are hidden, and the backend enforces the same permissions.

### 14.1 Navigation and passenger context

Keep selected date, departure, origin, destination, traveler count and currency visible through seat selection and checkout. Show held seats, a text-based alternative to the map, absolute expiry, fare breakdown and refund terms before payment. At the gate show a large text outcome, seat, pickup and a minimal identifying traveler label.

- Operator identity and access > Operators: Operator identity and access > Operators (UI-IAM-01)

- Operator identity and access > Staff: Operator identity and access > Staff (UI-IAM-02)

- Operator identity and access > Assignments: Operator identity and access > Assignments (UI-IAM-03)

- Operator identity and access > Sessions: Operator identity and access > Sessions (UI-IAM-04)

- Stations and route patterns > Stations: Stations and route patterns > Stations (UI-NET-01)

- Stations and route patterns > Routes: Stations and route patterns > Routes (UI-NET-02)

- Stations and route patterns > Stop calls: Stations and route patterns > Stop calls (UI-NET-03)

- Stations and route patterns > Distances: Stations and route patterns > Distances (UI-NET-04)

- Fleet and seat layouts > Layouts: Fleet and seat layouts > Layouts (UI-FLT-01)

- Fleet and seat layouts > Seats: Fleet and seat layouts > Seats (UI-FLT-02)

- Fleet and seat layouts > Vehicles: Fleet and seat layouts > Vehicles (UI-FLT-03)

- Fleet and seat layouts > Restrictions: Fleet and seat layouts > Restrictions (UI-FLT-04)

- Timetables and departures > Calendars: Timetables and departures > Calendars (UI-SCH-01)

- Timetables and departures > Exceptions: Timetables and departures > Exceptions (UI-SCH-02)

- Timetables and departures > Trips: Timetables and departures > Trips (UI-SCH-03)

- Timetables and departures > Trip calls: Timetables and departures > Trip calls (UI-SCH-04)

- Fares and quotations > Fare rules: Fares and quotations > Fare rules (UI-FAR-01)

- Fares and quotations > Promotions: Fares and quotations > Promotions (UI-FAR-02)

- Fares and quotations > Fee rules: Fares and quotations > Fee rules (UI-FAR-03)

- Fares and quotations > Quotes: Fares and quotations > Quotes (UI-FAR-04)

- Availability and seat holds > Leg inventory: Availability and seat holds > Leg inventory (UI-INV-01)

- Availability and seat holds > Holds: Availability and seat holds > Holds (UI-INV-02)

- Availability and seat holds > Hold items: Availability and seat holds > Hold items (UI-INV-03)

- Availability and seat holds > Inventory events: Availability and seat holds > Inventory events (UI-INV-04)

- Passenger identity and contact > Accounts: Passenger identity and contact > Accounts (UI-CUS-01)

- Passenger identity and contact > Travelers: Passenger identity and contact > Travelers (UI-CUS-02)

- Passenger identity and contact > Contacts: Passenger identity and contact > Contacts (UI-CUS-03)

- Passenger identity and contact > Preferences: Passenger identity and contact > Preferences (UI-CUS-04)

- Reservations and sales channels > Bookings: Reservations and sales channels > Bookings (UI-BKG-01)

- Reservations and sales channels > Booking items: Reservations and sales channels > Booking items (UI-BKG-02)

- Reservations and sales channels > Counter sales: Reservations and sales channels > Counter sales (UI-BKG-03)

- Reservations and sales channels > Booking events: Reservations and sales channels > Booking events (UI-BKG-04)

- Payments and reconciliation > Payment intents: Payments and reconciliation > Payment intents (UI-PAY-01)

- Payments and reconciliation > Provider events: Payments and reconciliation > Provider events (UI-PAY-02)

- Payments and reconciliation > Settlements: Payments and reconciliation > Settlements (UI-PAY-03)

- Payments and reconciliation > Reconciliation cases: Payments and reconciliation > Reconciliation cases (UI-PAY-04)

- Ticket issue and verification > Tickets: Ticket issue and verification > Tickets (UI-TKT-01)

- Ticket issue and verification > Ticket tokens: Ticket issue and verification > Ticket tokens (UI-TKT-02)

- Ticket issue and verification > Artifacts: Ticket issue and verification > Artifacts (UI-TKT-03)

- Ticket issue and verification > Delivery attempts: Ticket issue and verification > Delivery attempts (UI-TKT-04)

- Cancellation and exchange > Policies: Cancellation and exchange > Policies (UI-CHG-01)

- Cancellation and exchange > Cancellations: Cancellation and exchange > Cancellations (UI-CHG-02)

- Cancellation and exchange > Exchanges: Cancellation and exchange > Exchanges (UI-CHG-03)

- Cancellation and exchange > Refunds: Cancellation and exchange > Refunds (UI-CHG-04)

- Boarding and manifests > Manifests: Boarding and manifests > Manifests (UI-BRD-01)

- Boarding and manifests > Device assignments: Boarding and manifests > Device assignments (UI-BRD-02)

- Boarding and manifests > Scans: Boarding and manifests > Scans (UI-BRD-03)

- Boarding and manifests > Boarding events: Boarding and manifests > Boarding events (UI-BRD-04)

- Disruptions and vehicle changes > Incidents: Disruptions and vehicle changes > Incidents (UI-OPS-01)

- Disruptions and vehicle changes > Swaps: Disruptions and vehicle changes > Swaps (UI-OPS-02)

- Disruptions and vehicle changes > Reaccommodations: Disruptions and vehicle changes > Reaccommodations (UI-OPS-03)

- Disruptions and vehicle changes > Notices: Disruptions and vehicle changes > Notices (UI-OPS-04)

- Cash shifts and accounting export > Shifts: Cash shifts and accounting export > Shifts (UI-FIN-01)

- Cash shifts and accounting export > Cash movements: Cash shifts and accounting export > Cash movements (UI-FIN-02)

- Cash shifts and accounting export > Closings: Cash shifts and accounting export > Closings (UI-FIN-03)

- Cash shifts and accounting export > Journal exports: Cash shifts and accounting export > Journal exports (UI-FIN-04)

- Audit, reporting and service messages > Audit events: Audit, reporting and service messages > Audit events (UI-AUD-01)

- Audit, reporting and service messages > Report runs: Audit, reporting and service messages > Report runs (UI-AUD-02)

- Audit, reporting and service messages > Messages: Audit, reporting and service messages > Messages (UI-AUD-03)

- Audit, reporting and service messages > Imports: Audit, reporting and service messages > Imports (UI-AUD-04)

- Passenger travel > Find a bus: Passenger travel > Find a bus (UI-SCH-11)

- Passenger travel > Choose seats: Passenger travel > Choose seats (UI-INV-12)

- Passenger travel > Fare review: Passenger travel > Fare review (UI-FAR-13)

- Passenger travel > Checkout: Passenger travel > Checkout (UI-PAY-14)

- Passenger travel > Manage booking: Passenger travel > Manage booking (UI-BKG-15)

- Passenger travel > Change a trip: Passenger travel > Change a trip (UI-CHG-16)

- Passenger travel > Passenger profile: Passenger travel > Passenger profile (UI-CUS-17)

- Passenger travel > Mobile ticket: Passenger travel > Mobile ticket (UI-TKT-18)

Application navigation map (top-level sidebar groups)

Representative wireframes. The wireframes below are low-fidelity layouts for key screens; final visual design follows the component library and ICT BMC branding.

Wireframe — Routes (UI-NET-02)

Wireframe — Seats (UI-FLT-02)

Wireframe — Trips (UI-SCH-03)

Wireframe — Quotes (UI-FAR-04)

Wireframe — Holds (UI-INV-02)

Wireframe — Travelers (UI-CUS-02)

Wireframe — Bookings (UI-BKG-01)

Wireframe — Payment intents (UI-PAY-01)

Wireframe — Tickets (UI-TKT-01)

Wireframe — Refunds (UI-CHG-04)

Wireframe — Manifests (UI-BRD-01)

Wireframe — Swaps (UI-OPS-02)

### 14.2 Module-by-Module UI Specifications

#### 14.2.1 M01 Operator identity and access

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-IAM-01 | Operator identity and access > Operators | /ops/operators | Isolate operators by session tenant. | Operator-scoped list and detail. Show operator code, display name, default zone, sales enabled. | Filter, Inspect, suspend | iam.operators: API-IAM-001–005 |
| UI-IAM-02 | Operator identity and access > Staff | /ops/staff | Revoke access when a staff account is disabled. | Operator-scoped list and detail. Show operator id, email, role code, enabled. | Filter, Inspect, disable | iam.staff: API-IAM-006–011 |
| UI-IAM-03 | Operator identity and access > Assignments | /ops/assignments | Restrict counter activity to assigned stations. | Operator-scoped list and detail. Show staff id, station id, scope code, valid until, valid from. | Filter, Inspect | iam.assignments: API-IAM-012–016 |
| UI-IAM-04 | Operator identity and access > Sessions | /ops/sessions | Bind one signed-in principal to each session. | Operator-scoped list and detail. Show staff id, passenger id, token digest, expires at. | Filter, Inspect, rotate, logout | iam.sessions: API-IAM-017–020 |

#### 14.2.2 M02 Stations and route patterns

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-NET-01 | Stations and route patterns > Stations | /ops/stations | Publish boarding address and local time zone per station. | Operator-scoped list and detail. Show code, display name, zone, latitude, longitude. | Filter, Inspect | net.stations: API-NET-001–005 |
| UI-NET-02 | Stations and route patterns > Routes | /ops/routes | Version a route before changing its stopping pattern. | Operator-scoped list and detail. Show operator id, route code, revision, active. | Filter, Inspect, publish | net.routes: API-NET-006–011 |
| UI-NET-03 | Stations and route patterns > Stop calls | /ops/stop-calls | Distinguish repeated visits to the same station by stop occurrence. | Operator-scoped list and detail. Show route id, station id, ordinal, pickup, dropoff. | Filter, Inspect | net.stop_calls: API-NET-012–016 |
| UI-NET-04 | Stations and route patterns > Distances | /ops/distances | Store distance for each consecutive route leg. | Operator-scoped list and detail. Show start call id, end call id, distance km. | Filter, Inspect | net.distances: API-NET-017–021 |

#### 14.2.3 M03 Fleet and seat layouts

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-FLT-01 | Fleet and seat layouts > Layouts | /ops/layouts | Version seating layouts used by published departures. | Operator-scoped list and detail. Show operator id, layout code, revision, layout cells. | Filter, Inspect, publish | flt.layouts: API-FLT-001–006 |
| UI-FLT-02 | Fleet and seat layouts > Seats | /ops/seats | Identify sellable seats separately from aisles and driver space. | Operator-scoped list and detail. Show layout id, seat label, deck, row no, col no. | Filter, Inspect | flt.seats: API-FLT-007–011 |
| UI-FLT-03 | Fleet and seat layouts > Vehicles | /ops/vehicles | Validate vehicle capacity against its assigned layout. | Operator-scoped list and detail. Show layout id, fleet no, registration, capacity, available. | Filter, Inspect, retire | flt.vehicles: API-FLT-012–017 |
| UI-FLT-04 | Fleet and seat layouts > Restrictions | /ops/restrictions | Block a specific seat over a stated leg range. | Operator-scoped list and detail. Show trip id, seat id, from call id, to call id, reason. | Filter, Inspect | flt.restrictions: API-FLT-018–022 |

#### 14.2.4 M04 Timetables and departures

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-SCH-01 | Timetables and departures > Calendars | /ops/calendars | Generate departures only on selected operating days. | Operator-scoped list and detail. Show route id, weekdays, valid from, valid to. | Filter, Inspect | sch.calendars: API-SCH-001–005 |
| UI-SCH-02 | Timetables and departures > Exceptions | /ops/exceptions | Override the base calendar on one service date. | Operator-scoped list and detail. Show calendar id, service date, operates. | Filter, Inspect | sch.exceptions: API-SCH-006–010 |
| UI-SCH-03 | Timetables and departures > Trips | /ops/trips | Publish only departures with a validated timetable and layout. | Operator-scoped list and detail. Show route id, vehicle id, calendar id, service date, service code. | Filter, Inspect, publish, cancel | sch.trips: API-SCH-011–019 |
| UI-SCH-04 | Timetables and departures > Trip calls | /ops/trip-calls | Preserve ordered instants across midnight. | Operator-scoped list and detail. Show trip id, call id, arrival at, departure at, revised departure. | Filter, Inspect | sch.trip_calls: API-SCH-020–024 |
| UI-SCH-11 | Passenger travel > Find a bus | /search | Select origin, destination, local service date and passenger count. | Select origin, destination, local service date and passenger count. | Find a bus | sch.trips: API-SCH-017 |

#### 14.2.5 M05 Fares and quotations

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-FAR-01 | Fares and quotations > Fare rules | /ops/fare-rules | Select the effective segment and class fare on service date. | Operator-scoped list and detail. Show route id, seat class, fare, currency, valid from. | Filter, Inspect | far.fare_rules: API-FAR-001–005 |
| UI-FAR-02 | Fares and quotations > Promotions | /ops/promotions | Apply an eligible promotional discount once per qualifying passenger. | Operator-scoped list and detail. Show promo code, discount, max uses, valid to, redeemed count. | Filter, Inspect | far.promotions: API-FAR-006–010 |
| UI-FAR-03 | Fares and quotations > Fee rules | /ops/fee-rules | Apply a per-booking fee once irrespective of passenger count. | Operator-scoped list and detail. Show operator id, fee, fee basis, refundable. | Filter, Inspect | far.fee_rules: API-FAR-011–015 |
| UI-FAR-04 | Fares and quotations > Quotes | /ops/quotes | Bind quote to itinerary, traveler mix, currency and expiry. | Operator-scoped list and detail. Show trip id, from call id, to call id, amount, currency. | Filter, Inspect, price | far.quotes: API-FAR-016–019 |
| UI-FAR-13 | Passenger travel > Fare review | /checkout/quote | Itemize fare, discount, fee, currency and expiry before tender. | Itemize fare, discount, fee, currency and expiry before tender. | Fare review | far.quotes: API-FAR-018 |

#### 14.2.6 M06 Availability and seat holds

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-INV-01 | Availability and seat holds > Leg inventory | /ops/leg-inventory | Allocate each seat-leg once across all sales channels. | Operator-scoped list and detail. Show trip id, seat id, leg no, state code, version. | Filter, Inspect | inv.leg_inventory: API-INV-001–002 |
| UI-INV-02 | Availability and seat holds > Holds | /ops/holds | Create a time-limited hold for all requested seats in one transaction. | Operator-scoped list and detail. Show trip id, quote id, owner ref, expires at, owner kind. | Filter, Inspect, acquire, release, expire | inv.holds: API-INV-003–008 |
| UI-INV-03 | Availability and seat holds > Hold items | /ops/hold-items | Expand each held seat range into consecutive legs. | Operator-scoped list and detail. Show hold id, seat id, from call id, to call id, traveler ref. | Filter, Inspect | inv.hold_items: API-INV-009–010 |
| UI-INV-04 | Availability and seat holds > Inventory events | /ops/inventory-events | Append attributable allocation and release events. | Operator-scoped list and detail. Show hold id, trip id, seat id, event code, occurred at. | Filter, Inspect | inv.inventory_events: API-INV-011–012 |
| UI-INV-12 | Passenger travel > Choose seats | /seats | Show seat labels, deck, accessibility attributes, fare and remaining hold time. | Show seat labels, deck, accessibility attributes, fare and remaining hold time. | Choose seats | inv.holds: API-INV-007; sch.trips: API-SCH-019 |

#### 14.2.7 M07 Passenger identity and contact

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-CUS-01 | Passenger identity and contact > Accounts | /ops/accounts | Verify contact ownership before exposing booking history. | Operator-scoped list and detail. Show email, locale, verified at, operator id. | Filter, Inspect, verify | cus.accounts: API-CUS-001–006 |
| UI-CUS-02 | Passenger identity and contact > Travelers | /ops/travelers | Support several named travelers booked by one contact. | Operator-scoped list and detail. Show booking id, name display, category, assistance code. | Filter, Inspect | cus.travelers: API-CUS-007–011 |
| UI-CUS-03 | Passenger identity and contact > Contacts | /ops/contacts | Capture a reachable service contact for guest bookings. | Operator-scoped list and detail. Show booking id, contact value, channel, purpose, verified at. | Filter, Inspect | cus.contacts: API-CUS-012–016 |
| UI-CUS-04 | Passenger identity and contact > Preferences | /ops/preferences | Maintain separate promotional and service preferences. | Operator-scoped list and detail. Show account id, purpose, channel, allowed, changed at. | Filter, Inspect | cus.preferences: API-CUS-017–021 |
| UI-CUS-17 | Passenger travel > Passenger profile | /account | Manage contact language and purpose-specific notification preferences. | Manage contact language and purpose-specific notification preferences. | Passenger profile | cus.preferences: API-CUS-017–021 |

#### 14.2.8 M08 Reservations and sales channels

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-BKG-01 | Reservations and sales channels > Bookings | /ops/bookings | Confirm only a valid hold with an accepted settlement. | Operator-scoped list and detail. Show hold id, quote id, pnr, currency, total. | Filter, Inspect, confirm, retrieve | bkg.bookings: API-BKG-001–007 |
| UI-BKG-02 | Reservations and sales channels > Booking items | /ops/booking-items | Assign each traveler one entitlement for a specific trip segment. | Operator-scoped list and detail. Show booking id, traveler id, seat id, from call id, to call id. | Filter, Inspect | bkg.booking_items: API-BKG-008–009 |
| UI-BKG-03 | Reservations and sales channels > Counter sales | /ops/counter-sales | Use the same inventory checks for assisted sales. | Operator-scoped list and detail. Show booking id, shift id, agent id, tender type. | Filter, Inspect, sell | bkg.counter_sales: API-BKG-010–013 |
| UI-BKG-04 | Reservations and sales channels > Booking events | /ops/booking-events | Retain a chronological reservation history. | Operator-scoped list and detail. Show booking id, event code, actor ref, occurred at, operation key. | Filter, Inspect | bkg.booking_events: API-BKG-014–015 |
| UI-BKG-15 | Passenger travel > Manage booking | /my-trips | Verify booking access, inspect journey and download active tickets. | Verify booking access, inspect journey and download active tickets. | Manage booking | bkg.bookings: API-BKG-006; tkt.artifacts: API-TKT-013 |

#### 14.2.9 M09 Payments and reconciliation

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-PAY-01 | Payments and reconciliation > Payment intents | /ops/payment-intents | Bind each payment attempt to the expected amount and currency. | Operator-scoped list and detail. Show booking id, amount, currency, provider ref, operation key. | Filter, Inspect, initiate | pay.payment_intents: API-PAY-001–004 |
| UI-PAY-02 | Payments and reconciliation > Provider events | /ops/provider-events | Authenticate and deduplicate provider notifications. | Operator-scoped list and detail. Show intent id, provider event ref, payload digest, received at. | Filter, Inspect, ingest | pay.provider_events: API-PAY-005–007 |
| UI-PAY-03 | Payments and reconciliation > Settlements | /ops/settlements | Record captured funds even if the hold has expired. | Operator-scoped list and detail. Show intent id, amount, currency, captured at, tender currency. | Filter, Inspect, reconcile | pay.settlements: API-PAY-008–010 |
| UI-PAY-04 | Payments and reconciliation > Reconciliation cases | /ops/reconciliation-cases | Track unmatched or late captures to a documented outcome. | Operator-scoped list and detail. Show settlement id, reason code, owner id, resolution code, evidence ref. | Filter, Inspect, resolve | pay.reconciliation_cases: API-PAY-011–016 |
| UI-PAY-14 | Passenger travel > Checkout | /checkout/pay | Start payment and show pending, confirmed or reconciliation status. | Start payment and show pending, confirmed or reconciliation status. | Checkout | pay.payment_intents: API-PAY-003; bkg.bookings: API-BKG-006 |

#### 14.2.10 M10 Ticket issue and verification

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-TKT-01 | Ticket issue and verification > Tickets | /ops/tickets | Issue exactly one active ticket per confirmed entitlement. | Operator-scoped list and detail. Show item id, serial, revision, issued at, snapshot. | Filter, Inspect, issue, reissue | tkt.tickets: API-TKT-001–007 |
| UI-TKT-02 | Ticket issue and verification > Ticket tokens | /ops/ticket-tokens | Use an opaque verifiable boarding credential without embedded passenger contact. | Operator-scoped list and detail. Show ticket id, token digest, valid until. | Filter, Inspect, verify | tkt.ticket_tokens: API-TKT-008–010 |
| UI-TKT-03 | Ticket issue and verification > Artifacts | /ops/artifacts | Produce printable and mobile tickets with local boarding details. | Operator-scoped list and detail. Show ticket id, locale, object key, content digest, snapshot. | Filter, Inspect, download | tkt.artifacts: API-TKT-011–013 |
| UI-TKT-04 | Ticket issue and verification > Delivery attempts | /ops/delivery-attempts | Track ticket delivery separately from issuance. | Operator-scoped list and detail. Show ticket id, channel, outcome, provider ref. | Filter, Inspect, resend | tkt.delivery_attempts: API-TKT-014–016 |
| UI-TKT-18 | Passenger travel > Mobile ticket | /ticket | Present ticket revision and opaque QR with local pickup address. | Present ticket revision and opaque QR with local pickup address. | Mobile ticket | tkt.artifacts: API-TKT-013 |

#### 14.2.11 M11 Cancellation and exchange

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-CHG-01 | Cancellation and exchange > Policies | /ops/policies | Version cancellation terms and bind the applicable policy to sale. | Operator-scoped list and detail. Show operator id, version, cutoff minutes, penalty. | Filter, Inspect | chg.policies: API-CHG-001–005 |
| UI-CHG-02 | Cancellation and exchange > Cancellations | /ops/cancellations | Cancel selected eligible items without voiding the group. | Operator-scoped list and detail. Show item id, policy id, reason code, requested at, penalty. | Filter, Inspect, cancel | chg.cancellations: API-CHG-006–012 |
| UI-CHG-03 | Cancellation and exchange > Exchanges | /ops/exchanges | Secure replacement inventory before relinquishing the original. | Operator-scoped list and detail. Show old item id, new hold id, fare delta, operation key. | Filter, Inspect, exchange | chg.exchanges: API-CHG-013–019 |
| UI-CHG-04 | Cancellation and exchange > Refunds | /ops/refunds | Compute refund from paid refundable components less penalty. | Operator-scoped list and detail. Show cancel id, settlement id, amount, provider ref, operation key. | Filter, Inspect, request, approve, submit | chg.refunds: API-CHG-020–025 |
| UI-CHG-16 | Passenger travel > Change a trip | /my-trips/change | Select affected traveler, preview policy charges and confirm. | Select affected traveler, preview policy charges and confirm. | Change a trip | chg.cancellations: API-CHG-010; chg.exchanges: API-CHG-017 |

#### 14.2.12 M12 Boarding and manifests

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-BRD-01 | Boarding and manifests > Manifests | /ops/manifests | Generate a boarding list specific to trip and pickup stop. | Operator-scoped list and detail. Show trip id, call id, revision, generated at, entries. | Filter, Inspect, generate | brd.manifests: API-BRD-001–006 |
| UI-BRD-02 | Boarding and manifests > Device assignments | /ops/device-assignments | Limit scanner access to its assigned trip and active shift. | Operator-scoped list and detail. Show trip id, device code, staff id, expires at. | Filter, Inspect | brd.device_assignments: API-BRD-007–011 |
| UI-BRD-03 | Boarding and manifests > Scans | /ops/scans | Accept a current ticket once at its authorized boarding point. | Operator-scoped list and detail. Show ticket id, trip id, call id, scanned at, outcome code. | Filter, Inspect, board | brd.scans: API-BRD-012–014 |
| UI-BRD-04 | Boarding and manifests > Boarding events | /ops/boarding-events | Record manual boarding corrections with a supervisor reason. | Operator-scoped list and detail. Show ticket id, event code, actor id, reason code. | Filter, Inspect, correct | brd.boarding_events: API-BRD-015–019 |

#### 14.2.13 M13 Disruptions and vehicle changes

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-OPS-01 | Disruptions and vehicle changes > Incidents | /ops/incidents | Record delays and cancellations against the affected trip. | Operator-scoped list and detail. Show trip id, incident type, opened at, note. | Filter, Inspect, announce | ops.incidents: API-OPS-001–006 |
| UI-OPS-02 | Disruptions and vehicle changes > Swaps | /ops/swaps | Revalidate seat and accessibility attributes on vehicle replacement. | Operator-scoped list and detail. Show trip id, old vehicle id, new vehicle id, initiated at. | Filter, Inspect, apply | ops.swaps: API-OPS-007–012 |
| UI-OPS-03 | Disruptions and vehicle changes > Reaccommodations | /ops/reaccommodations | Offer verified alternatives to displaced travelers. | Operator-scoped list and detail. Show item id, incident id, alternate trip id, outcome code, replacement item id. | Filter, Inspect, accept | ops.reaccommodations: API-OPS-013–018 |
| UI-OPS-04 | Disruptions and vehicle changes > Notices | /ops/notices | Notify only affected active travelers once per disruption revision. | Operator-scoped list and detail. Show incident id, audience code, locale, message text. | Filter, Inspect, dispatch | ops.notices: API-OPS-019–024 |

#### 14.2.14 M14 Cash shifts and accounting export

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-FIN-01 | Cash shifts and accounting export > Shifts | /ops/shifts | Prevent overlapping open till shifts for one cashier and till. | Operator-scoped list and detail. Show station id, cashier id, opening float, currency, till code. | Filter, Inspect, open, close | fin.shifts: API-FIN-001–007 |
| UI-FIN-02 | Cash shifts and accounting export > Cash movements | /ops/cash-movements | Record immutable receipts and authorized cash payouts. | Operator-scoped list and detail. Show shift id, booking id, amount, movement type, reversal of. | Filter, Inspect, reverse | fin.cash_movements: API-FIN-008–010 |
| UI-FIN-03 | Cash shifts and accounting export > Closings | /ops/closings | Calculate variance from counted cash less expected cash. | Operator-scoped list and detail. Show shift id, counted, expected, variance, reviewed by. | Filter, Inspect, review | fin.closings: API-FIN-011–016 |
| UI-FIN-04 | Cash shifts and accounting export > Journal exports | /ops/journal-exports | Export balanced postings per event and currency. | Operator-scoped list and detail. Show settlement id, event ref, debit, credit, currency. | Filter, Inspect, export | fin.journal_exports: API-FIN-017–019 |

#### 14.2.15 M15 Audit, reporting and service messages

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-AUD-01 | Audit, reporting and service messages > Audit events | /ops/audit-events | Record operator, actor, reason and time for privileged overrides. | Operator-scoped list and detail. Show actor ref, event type, target ref, occurred at, reason text. | Filter, Inspect | aud.audit_events: API-AUD-001–002 |
| UI-AUD-02 | Audit, reporting and service messages > Report runs | /ops/report-runs | Apply the requester's operator and station scope to every report. | Operator-scoped list and detail. Show requested by, report code, filters, cutoff at, export object key. | Filter, Inspect, run | aud.report_runs: API-AUD-003–008 |
| UI-AUD-03 | Audit, reporting and service messages > Messages | /ops/messages | Queue booking confirmations and notices independently of checkout success. | Operator-scoped list and detail. Show booking id, purpose code, channel, operation key, delivery state. | Filter, Inspect, dispatch | aud.messages: API-AUD-009–011 |
| UI-AUD-04 | Audit, reporting and service messages > Imports | /ops/imports | Stage and validate timetable and fleet imports before publication. | Operator-scoped list and detail. Show operator id, source digest, row count, errors, source rows. | Filter, Inspect, validate, commit | aud.imports: API-AUD-012–018 |

#### 14.2.16 Authentication

| Screen ID | Sidebar Screen | URL Route | Page Purpose | Layout, Table Columns and Forms | Search, Filters and Actions | API Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-AUT-01 | Login | /login | Open a scoped staff or passenger session. | Operator, account identifier and authentication challenge. | Sign in, verify | iam.auth: API-IAM-021–023 |

### 14.3 Screen Inventory and Application Sitemap

The application has 69 screens. Routes are prefixed by the locale (/en, /km). Detail routes follow /<list route>/[id] and creation routes /<list route>/new.

| Screen ID | Module | Sidebar path | Route |
| --- | --- | --- | --- |
| UI-IAM-01 | M01 Operator identity and access | Operator identity and access > Operators | /ops/operators |
| UI-IAM-02 | M01 Operator identity and access | Operator identity and access > Staff | /ops/staff |
| UI-IAM-03 | M01 Operator identity and access | Operator identity and access > Assignments | /ops/assignments |
| UI-IAM-04 | M01 Operator identity and access | Operator identity and access > Sessions | /ops/sessions |
| UI-NET-01 | M02 Stations and route patterns | Stations and route patterns > Stations | /ops/stations |
| UI-NET-02 | M02 Stations and route patterns | Stations and route patterns > Routes | /ops/routes |
| UI-NET-03 | M02 Stations and route patterns | Stations and route patterns > Stop calls | /ops/stop-calls |
| UI-NET-04 | M02 Stations and route patterns | Stations and route patterns > Distances | /ops/distances |
| UI-FLT-01 | M03 Fleet and seat layouts | Fleet and seat layouts > Layouts | /ops/layouts |
| UI-FLT-02 | M03 Fleet and seat layouts | Fleet and seat layouts > Seats | /ops/seats |
| UI-FLT-03 | M03 Fleet and seat layouts | Fleet and seat layouts > Vehicles | /ops/vehicles |

14.3 Screen Inventory and Application Sitemap

| Screen ID | Module | Sidebar path | Route |
| --- | --- | --- | --- |
| UI-FLT-04 | M03 Fleet and seat layouts | Fleet and seat layouts > Restrictions | /ops/restrictions |
| UI-SCH-01 | M04 Timetables and departures | Timetables and departures > Calendars | /ops/calendars |
| UI-SCH-02 | M04 Timetables and departures | Timetables and departures > Exceptions | /ops/exceptions |
| UI-SCH-03 | M04 Timetables and departures | Timetables and departures > Trips | /ops/trips |
| UI-SCH-04 | M04 Timetables and departures | Timetables and departures > Trip calls | /ops/trip-calls |
| UI-FAR-01 | M05 Fares and quotations | Fares and quotations > Fare rules | /ops/fare-rules |
| UI-FAR-02 | M05 Fares and quotations | Fares and quotations > Promotions | /ops/promotions |
| UI-FAR-03 | M05 Fares and quotations | Fares and quotations > Fee rules | /ops/fee-rules |
| UI-FAR-04 | M05 Fares and quotations | Fares and quotations > Quotes | /ops/quotes |
| UI-INV-01 | M06 Availability and seat holds | Availability and seat holds > Leg inventory | /ops/leg-inventory |
| UI-INV-02 | M06 Availability and seat holds | Availability and seat holds > Holds | /ops/holds |
| UI-INV-03 | M06 Availability and seat holds | Availability and seat holds > Hold items | /ops/hold-items |
| UI-INV-04 | M06 Availability and seat holds | Availability and seat holds > Inventory events | /ops/inventory-events |
| UI-CUS-01 | M07 Passenger identity and contact | Passenger identity and contact > Accounts | /ops/accounts |
| UI-CUS-02 | M07 Passenger identity and contact | Passenger identity and contact > Travelers | /ops/travelers |
| UI-CUS-03 | M07 Passenger identity and contact | Passenger identity and contact > Contacts | /ops/contacts |
| UI-CUS-04 | M07 Passenger identity and contact | Passenger identity and contact > Preferences | /ops/preferences |

14.3 Screen Inventory and Application Sitemap

| Screen ID | Module | Sidebar path | Route |
| --- | --- | --- | --- |
| UI-BKG-01 | M08 Reservations and sales channels | Reservations and sales channels > Bookings | /ops/bookings |
| UI-BKG-02 | M08 Reservations and sales channels | Reservations and sales channels > Booking items | /ops/booking-items |
| UI-BKG-03 | M08 Reservations and sales channels | Reservations and sales channels > Counter sales | /ops/counter-sales |
| UI-BKG-04 | M08 Reservations and sales channels | Reservations and sales channels > Booking events | /ops/booking-events |
| UI-PAY-01 | M09 Payments and reconciliation | Payments and reconciliation > Payment intents | /ops/payment-intents |
| UI-PAY-02 | M09 Payments and reconciliation | Payments and reconciliation > Provider events | /ops/provider-events |
| UI-PAY-03 | M09 Payments and reconciliation | Payments and reconciliation > Settlements | /ops/settlements |
| UI-PAY-04 | M09 Payments and reconciliation | Payments and reconciliation > Reconciliation cases | /ops/reconciliation-cases |
| UI-TKT-01 | M10 Ticket issue and verification | Ticket issue and verification > Tickets | /ops/tickets |
| UI-TKT-02 | M10 Ticket issue and verification | Ticket issue and verification > Ticket tokens | /ops/ticket-tokens |
| UI-TKT-03 | M10 Ticket issue and verification | Ticket issue and verification > Artifacts | /ops/artifacts |
| UI-TKT-04 | M10 Ticket issue and verification | Ticket issue and verification > Delivery attempts | /ops/delivery-attempts |
| UI-CHG-01 | M11 Cancellation and exchange | Cancellation and exchange > Policies | /ops/policies |
| UI-CHG-02 | M11 Cancellation and exchange | Cancellation and exchange > Cancellations | /ops/cancellations |
| UI-CHG-03 | M11 Cancellation and exchange | Cancellation and exchange > Exchanges | /ops/exchanges |
| UI-CHG-04 | M11 Cancellation and exchange | Cancellation and exchange > Refunds | /ops/refunds |
| UI-BRD-01 | M12 Boarding and manifests | Boarding and manifests > Manifests | /ops/manifests |

14.3 Screen Inventory and Application Sitemap

| Screen ID | Module | Sidebar path | Route |
| --- | --- | --- | --- |
| UI-BRD-02 | M12 Boarding and manifests | Boarding and manifests > Device assignments | /ops/device-assignments |
| UI-BRD-03 | M12 Boarding and manifests | Boarding and manifests > Scans | /ops/scans |
| UI-BRD-04 | M12 Boarding and manifests | Boarding and manifests > Boarding events | /ops/boarding-events |
| UI-OPS-01 | M13 Disruptions and vehicle changes | Disruptions and vehicle changes > Incidents | /ops/incidents |
| UI-OPS-02 | M13 Disruptions and vehicle changes | Disruptions and vehicle changes > Swaps | /ops/swaps |
| UI-OPS-03 | M13 Disruptions and vehicle changes | Disruptions and vehicle changes > Reaccommodations | /ops/reaccommodations |
| UI-OPS-04 | M13 Disruptions and vehicle changes | Disruptions and vehicle changes > Notices | /ops/notices |
| UI-FIN-01 | M14 Cash shifts and accounting export | Cash shifts and accounting export > Shifts | /ops/shifts |
| UI-FIN-02 | M14 Cash shifts and accounting export | Cash shifts and accounting export > Cash movements | /ops/cash-movements |
| UI-FIN-03 | M14 Cash shifts and accounting export | Cash shifts and accounting export > Closings | /ops/closings |
| UI-FIN-04 | M14 Cash shifts and accounting export | Cash shifts and accounting export > Journal exports | /ops/journal-exports |
| UI-AUD-01 | M15 Audit, reporting and service messages | Audit, reporting and service messages > Audit events | /ops/audit-events |
| UI-AUD-02 | M15 Audit, reporting and service messages | Audit, reporting and service messages > Report runs | /ops/report-runs |
| UI-AUD-03 | M15 Audit, reporting and service messages | Audit, reporting and service messages > Messages | /ops/messages |
| UI-AUD-04 | M15 Audit, reporting and service messages | Audit, reporting and service messages > Imports | /ops/imports |
| UI-SCH-11 | M04 Timetables and departures | Passenger travel > Find a bus | /search |
| UI-INV-12 | M06 Availability and seat holds | Passenger travel > Choose seats | /seats |

14.3 Screen Inventory and Application Sitemap

| Screen ID | Module | Sidebar path | Route |
| --- | --- | --- | --- |
| UI-FAR-13 | M05 Fares and quotations | Passenger travel > Fare review | /checkout/quote |
| UI-PAY-14 | M09 Payments and reconciliation | Passenger travel > Checkout | /checkout/pay |
| UI-BKG-15 | M08 Reservations and sales channels | Passenger travel > Manage booking | /my-trips |
| UI-CHG-16 | M11 Cancellation and exchange | Passenger travel > Change a trip | /my-trips/change |
| UI-CUS-17 | M07 Passenger identity and contact | Passenger travel > Passenger profile | /account |
| UI-TKT-18 | M10 Ticket issue and verification | Passenger travel > Mobile ticket | /ticket |
| UI-AUT-01 | M01 Operator identity and access | Login | /login |

### 14.4 UI and API Mapping

Every functional requirement that has a user interface is mapped to its screens; requirements without a screen are backend-only behaviours (listed in Appendix N). Each screen action invokes the endpoints listed for that screen in Section 14.2, and each endpoint carries the permission code shown in Section 15.

| Screen ID | Functional requirements implemented | Endpoints (count) |
| --- | --- | --- |
| UI-IAM-01 | FR-001, FR-002 | 5 |
| UI-IAM-02 | FR-003, FR-004 | 6 |
| UI-IAM-03 | FR-005, FR-006 | 5 |
| UI-IAM-04 | FR-007, FR-008 | 4 |
| UI-NET-01 | FR-009, FR-010 | 5 |
| UI-NET-02 | FR-011, FR-012 | 6 |

14.4 UI and API Mapping

| Screen ID | Functional requirements implemented | Endpoints (count) |
| --- | --- | --- |
| UI-NET-03 | FR-013, FR-014 | 5 |
| UI-NET-04 | FR-015, FR-016 | 5 |
| UI-FLT-01 | FR-017, FR-018 | 6 |
| UI-FLT-02 | FR-019, FR-020 | 5 |
| UI-FLT-03 | FR-021, FR-022 | 6 |
| UI-FLT-04 | FR-023, FR-024 | 5 |
| UI-SCH-01 | FR-025, FR-026 | 5 |
| UI-SCH-02 | FR-027, FR-028 | 5 |
| UI-SCH-03 | FR-029, FR-030, FR-033, FR-034, FR-044, FR-045 | 9 |
| UI-SCH-04 | FR-031, FR-032 | 5 |
| UI-FAR-01 | FR-035, FR-036 | 5 |
| UI-FAR-02 | FR-037, FR-038 | 5 |
| UI-FAR-03 | FR-039, FR-040 | 5 |
| UI-FAR-04 | FR-041, FR-042, FR-043 | 4 |
| UI-INV-01 | FR-044, FR-045 | 2 |
| UI-INV-02 | FR-046, FR-047 | 6 |
| UI-INV-03 | FR-048, FR-049 | 2 |

14.4 UI and API Mapping

| Screen ID | Functional requirements implemented | Endpoints (count) |
| --- | --- | --- |
| UI-INV-04 | FR-050, FR-051 | 2 |
| UI-CUS-01 | FR-052, FR-053 | 6 |
| UI-CUS-02 | FR-054, FR-055 | 5 |
| UI-CUS-03 | FR-056, FR-057 | 5 |
| UI-CUS-04 | FR-058, FR-059 | 5 |
| UI-BKG-01 | FR-060, FR-061, FR-062 | 7 |
| UI-BKG-02 | FR-063, FR-064 | 2 |
| UI-BKG-03 | FR-065, FR-066 | 4 |
| UI-BKG-04 | FR-067, FR-068 | 2 |
| UI-PAY-01 | FR-069, FR-070 | 4 |
| UI-PAY-02 | FR-071, FR-072 | 3 |
| UI-PAY-03 | FR-073, FR-074 | 3 |
| UI-PAY-04 | FR-075, FR-076 | 6 |
| UI-TKT-01 | FR-077, FR-078 | 7 |
| UI-TKT-02 | FR-079, FR-080 | 3 |
| UI-TKT-03 | FR-081, FR-082, FR-085 | 3 |
| UI-TKT-04 | FR-083, FR-084, FR-085 | 3 |

14.4 UI and API Mapping

| Screen ID | Functional requirements implemented | Endpoints (count) |
| --- | --- | --- |
| UI-CHG-01 | FR-086, FR-087 | 5 |
| UI-CHG-02 | FR-088, FR-089, FR-094 | 7 |
| UI-CHG-03 | FR-090, FR-091, FR-094 | 7 |
| UI-CHG-04 | FR-092, FR-093 | 6 |
| UI-BRD-01 | FR-095, FR-096, FR-103 | 6 |
| UI-BRD-02 | FR-097, FR-098 | 5 |
| UI-BRD-03 | FR-099, FR-100 | 3 |
| UI-BRD-04 | FR-101, FR-102, FR-103 | 5 |
| UI-OPS-01 | FR-104, FR-105 | 6 |
| UI-OPS-02 | FR-106, FR-107 | 6 |
| UI-OPS-03 | FR-108, FR-109 | 6 |
| UI-OPS-04 | FR-110, FR-111 | 6 |
| UI-FIN-01 | FR-112, FR-113 | 7 |
| UI-FIN-02 | FR-114, FR-115 | 3 |
| UI-FIN-03 | FR-116, FR-117 | 6 |
| UI-FIN-04 | FR-118, FR-119 | 3 |
| UI-AUD-01 | FR-120, FR-121 | 2 |

14.4 UI and API Mapping

| Screen ID | Functional requirements implemented | Endpoints (count) |
| --- | --- | --- |
| UI-AUD-02 | FR-122, FR-123, FR-128 | 6 |
| UI-AUD-03 | FR-124, FR-125 | 3 |
| UI-AUD-04 | FR-126, FR-127 | 7 |
| UI-SCH-11 | FR-029, FR-033 | 1 |
| UI-INV-12 | FR-034, FR-044, FR-045, FR-046 | 2 |
| UI-FAR-13 | FR-041, FR-043 | 1 |
| UI-PAY-14 | FR-060, FR-062, FR-069 | 2 |
| UI-BKG-15 | FR-060, FR-062, FR-081, FR-085 | 2 |
| UI-CHG-16 | FR-088, FR-090 | 2 |
| UI-CUS-17 | FR-058, FR-059 | 5 |
| UI-TKT-18 | FR-081, FR-085 | 1 |
| UI-AUT-01 | FR-060 | 3 |

# 15. API Specifications

### 15.1 Contract conventions

All paths begin /api/v1. Public search accepts origin and destination occurrence or station, date, traveler count and locale; return published services only. Seat availability is advisory. Guest and account mutations require a scoped session. For resource creation and commands use the specified JSON schema, authorization and stable operation key. An identical retry returns the saved response; a changed payload under the same key returns 409.

### 15.1.1 Guest checkout bootstrap

Before a hold or booking exists, request and complete a contact challenge through POST /api/v1/auth/challenge. Return a short-lived guest checkout reference scoped to the operator, contact and checkout actions. Attach it to the hold. Opening a pending booking binds that guest context to exactly one PNR, replaces the checkout scope with a booking scope, and preserves its existing hold ownership reference. A later retrieval requires a fresh booking-specific challenge. Neither a contact match alone nor a checkout reference from a different cart grants access.

### 15.1.2 Reservation boundary

POST /api/v1/holds/acquire takes quote ID, trip ID, requested layout revision and selected seat/range pairs. Return hold ID, authoritative expiration and quoted amount, or a conflict identifying unavailable selections. Return 422 for invalid stop order. A provider callback is machine-authenticated, even though it does not carry a passenger bearer token.

### 15.2 M01 Operator identity and access Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-IAM-001 | GET | /api/v1/operators | List operators (paged, filtered, sorted, scoped). | iam.operators:V | Query: page, page_size, sort, filter, q → 200 Page[OperatorListItem]; 401/403/422. |
| API-IAM-002 | POST | /api/v1/operators | Create operators (draft for documents). | iam.operators:C | OperatorCreate → 201 OperatorRead; 409 DUPLICATE_*, 422. |
| API-IAM-003 | GET | /api/v1/operators/{id} | Get one operators with lines and links. | iam.operators:V | → 200 OperatorRead; 404. |
| API-IAM-004 | PATCH | /api/v1/operators/{id} | Update operators (draft/editable fields only). | iam.operators:U | OperatorUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-IAM-005 | POST | /api/v1/operators/{id}/suspend | Suspend action on operators. | iam.operators:M | SuspendRequest (row_version, reason) → 200 OperatorRead; 409 INVALID_STATE, 422. |
| API-IAM-006 | GET | /api/v1/staff | List staff (paged, filtered, sorted, scoped). | iam.staff:V | Query: page, page_size, sort, filter, q → 200 Page[StaffListItem]; 401/403/422. |
| API-IAM-007 | POST | /api/v1/staff | Create staff (draft for documents). | iam.staff:C | StaffCreate → 201 StaffRead; 409 DUPLICATE_*, 422. |
| API-IAM-008 | GET | /api/v1/staff/{id} | Get one staff with lines and links. | iam.staff:V | → 200 StaffRead; 404. |
| API-IAM-009 | PATCH | /api/v1/staff/{id} | Update staff (draft/editable fields only). | iam.staff:U | StaffUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-IAM-010 | POST | /api/v1/staff/{id}/disable | Disable action on staff. | iam.staff:M | DisableRequest (row_version, parameters) → 200 StaffRead; 409 INVALID_STATE, 422. |
| API-IAM-011 | GET | /api/v1/staff/{id}/history | Read-only view "history" of staff. | iam.staff:V | Query parameters → 200 HistoryResponse. |
| API-IAM-012 | GET | /api/v1/assignments | List assignments (paged, filtered, sorted, scoped). | iam.assignments:V | Query: page, page_size, sort, filter, q → 200 Page[AssignmentListItem]; 401/403/422. |

15.2 M01 Operator identity and access Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-IAM-013 | POST | /api/v1/assignments | Create assignments (draft for documents). | iam.assignments:C | AssignmentCreate → 201 AssignmentRead; 409 DUPLICATE_*, 422. |
| API-IAM-014 | GET | /api/v1/assignments/{id} | Get one assignments with lines and links. | iam.assignments:V | → 200 AssignmentRead; 404. |
| API-IAM-015 | PATCH | /api/v1/assignments/{id} | Update assignments (draft/editable fields only). | iam.assignments:U | AssignmentUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-IAM-016 | GET | /api/v1/assignments/{id}/history | Read-only view "history" of assignments. | iam.assignments:V | Query parameters → 200 HistoryResponse. |
| API-IAM-017 | GET | /api/v1/sessions | List sessions (paged, filtered, sorted, scoped). | iam.sessions:V | Query: page, page_size, sort, filter, q → 200 Page[SessionListItem]; 401/403/422. |
| API-IAM-018 | GET | /api/v1/sessions/{id} | Get one sessions with lines and links. | iam.sessions:V | → 200 SessionRead; 404. |
| API-IAM-019 | POST | /api/v1/sessions/{id}/rotate | Rotate action on sessions. | iam.sessions:M | RotateRequest (row_version, parameters) → 200 SessionRead; 409 INVALID_STATE, 422. |
| API-IAM-020 | POST | /api/v1/sessions/{id}/logout | Logout action on sessions. | Authenticated user (own data) | LogoutRequest (row_version, parameters) → 200 SessionRead; 409 INVALID_STATE, 422. |
| API-IAM-021 | POST | /api/v1/auth/login | Login action on authentication. | Public (credential challenge) | LoginRequest (row_version, parameters) → 200 AuthRead; 409 INVALID_STATE, 422. |
| API-IAM-022 | POST | /api/v1/auth/challenge | Challenge action on authentication. | Public (credential challenge) | Booking or account challenge with scoped proof → 200 verified session or 202 challenge; 401 / 429. |
| API-IAM-023 | POST | /api/v1/auth/refresh | Refresh action on authentication. | Public (credential challenge) | RefreshRequest (row_version, parameters) → 200 AuthRead; 409 INVALID_STATE, 422. |

### 15.3 M02 Stations and route patterns Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-NET-001 | GET | /api/v1/stations | List stations (paged, filtered, sorted, scoped). | net.stations:V | Query: page, page_size, sort, filter, q → 200 Page[StationListItem]; 401/403/422. |
| API-NET-002 | POST | /api/v1/stations | Create stations (draft for documents). | net.stations:C | StationCreate → 201 StationRead; 409 DUPLICATE_*, 422. |
| API-NET-003 | GET | /api/v1/stations/{id} | Get one stations with lines and links. | net.stations:V | → 200 StationRead; 404. |
| API-NET-004 | PATCH | /api/v1/stations/{id} | Update stations (draft/editable fields only). | net.stations:U | StationUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-NET-005 | GET | /api/v1/stations/{id}/history | Read-only view "history" of stations. | net.stations:V | Query parameters → 200 HistoryResponse. |
| API-NET-006 | GET | /api/v1/routes | List routes (paged, filtered, sorted, scoped). | net.routes:V | Query: page, page_size, sort, filter, q → 200 Page[RouteListItem]; 401/403/422. |
| API-NET-007 | POST | /api/v1/routes | Create routes (draft for documents). | net.routes:C | RouteCreate → 201 RouteRead; 409 DUPLICATE_*, 422. |
| API-NET-008 | GET | /api/v1/routes/{id} | Get one routes with lines and links. | net.routes:V | → 200 RouteRead; 404. |
| API-NET-009 | PATCH | /api/v1/routes/{id} | Update routes (draft/editable fields only). | net.routes:U | RouteUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-NET-010 | POST | /api/v1/routes/{id}/publish | Publish action on routes. | net.routes:M | PublishRequest (row_version, parameters) → 200 RouteRead; 409 INVALID_STATE, 422. |
| API-NET-011 | GET | /api/v1/routes/{id}/history | Read-only view "history" of routes. | net.routes:V | Query parameters → 200 HistoryResponse. |
| API-NET-012 | GET | /api/v1/stop-calls | List stop calls (paged, filtered, sorted, scoped). | net.stop_calls:V | Query: page, page_size, sort, filter, q → 200 Page[StopCallListItem]; 401/403/422. |
| API-NET-013 | POST | /api/v1/stop-calls | Create stop calls (draft for documents). | net.stop_calls:C | StopCallCreate → 201 StopCallRead; 409 DUPLICATE_*, 422. |

15.3 M02 Stations and route patterns Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-NET-014 | GET | /api/v1/stop-calls/{id} | Get one stop calls with lines and links. | net.stop_calls:V | → 200 StopCallRead; 404. |
| API-NET-015 | PATCH | /api/v1/stop-calls/{id} | Update stop calls (draft/editable fields only). | net.stop_calls:U | StopCallUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-NET-016 | GET | /api/v1/stop-calls/{id}/history | Read-only view "history" of stop calls. | net.stop_calls:V | Query parameters → 200 HistoryResponse. |
| API-NET-017 | GET | /api/v1/distances | List distances (paged, filtered, sorted, scoped). | net.distances:V | Query: page, page_size, sort, filter, q → 200 Page[DistanceListItem]; 401/403/422. |
| API-NET-018 | POST | /api/v1/distances | Create distances (draft for documents). | net.distances:C | DistanceCreate → 201 DistanceRead; 409 DUPLICATE_*, 422. |
| API-NET-019 | GET | /api/v1/distances/{id} | Get one distances with lines and links. | net.distances:V | → 200 DistanceRead; 404. |
| API-NET-020 | PATCH | /api/v1/distances/{id} | Update distances (draft/editable fields only). | net.distances:U | DistanceUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-NET-021 | GET | /api/v1/distances/{id}/history | Read-only view "history" of distances. | net.distances:V | Query parameters → 200 HistoryResponse. |

### 15.4 M03 Fleet and seat layouts Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FLT-001 | GET | /api/v1/layouts | List layouts (paged, filtered, sorted, scoped). | flt.layouts:V | Query: page, page_size, sort, filter, q → 200 Page[LayoutListItem]; 401/403/422. |
| API-FLT-002 | POST | /api/v1/layouts | Create layouts (draft for documents). | flt.layouts:C | LayoutCreate → 201 LayoutRead; 409 DUPLICATE_*, 422. |
| API-FLT-003 | GET | /api/v1/layouts/{id} | Get one layouts with lines and links. | flt.layouts:V | → 200 LayoutRead; 404. |
| API-FLT-004 | PATCH | /api/v1/layouts/{id} | Update layouts (draft/editable fields only). | flt.layouts:U | LayoutUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FLT-005 | POST | /api/v1/layouts/{id}/publish | Publish action on layouts. | flt.layouts:M | PublishRequest (row_version, parameters) → 200 LayoutRead; 409 INVALID_STATE, 422. |
| API-FLT-006 | GET | /api/v1/layouts/{id}/history | Read-only view "history" of layouts. | flt.layouts:V | Query parameters → 200 HistoryResponse. |
| API-FLT-007 | GET | /api/v1/seats | List seats (paged, filtered, sorted, scoped). | flt.seats:V | Query: page, page_size, sort, filter, q → 200 Page[SeatListItem]; 401/403/422. |
| API-FLT-008 | POST | /api/v1/seats | Create seats (draft for documents). | flt.seats:C | SeatCreate → 201 SeatRead; 409 DUPLICATE_*, 422. |
| API-FLT-009 | GET | /api/v1/seats/{id} | Get one seats with lines and links. | flt.seats:V | → 200 SeatRead; 404. |
| API-FLT-010 | PATCH | /api/v1/seats/{id} | Update seats (draft/editable fields only). | flt.seats:U | SeatUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FLT-011 | GET | /api/v1/seats/{id}/history | Read-only view "history" of seats. | flt.seats:V | Query parameters → 200 HistoryResponse. |
| API-FLT-012 | GET | /api/v1/vehicles | List vehicles (paged, filtered, sorted, scoped). | flt.vehicles:V | Query: page, page_size, sort, filter, q → 200 Page[VehicleListItem]; 401/403/422. |
| API-FLT-013 | POST | /api/v1/vehicles | Create vehicles (draft for documents). | flt.vehicles:C | VehicleCreate → 201 VehicleRead; 409 DUPLICATE_*, 422. |

15.4 M03 Fleet and seat layouts Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FLT-014 | GET | /api/v1/vehicles/{id} | Get one vehicles with lines and links. | flt.vehicles:V | → 200 VehicleRead; 404. |
| API-FLT-015 | PATCH | /api/v1/vehicles/{id} | Update vehicles (draft/editable fields only). | flt.vehicles:U | VehicleUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FLT-016 | POST | /api/v1/vehicles/{id}/retire | Retire action on vehicles. | flt.vehicles:M | RetireRequest (row_version, parameters) → 200 VehicleRead; 409 INVALID_STATE, 422. |
| API-FLT-017 | GET | /api/v1/vehicles/{id}/history | Read-only view "history" of vehicles. | flt.vehicles:V | Query parameters → 200 HistoryResponse. |
| API-FLT-018 | GET | /api/v1/restrictions | List restrictions (paged, filtered, sorted, scoped). | flt.restrictions:V | Query: page, page_size, sort, filter, q → 200 Page[RestrictionListItem]; 401/403/422. |
| API-FLT-019 | POST | /api/v1/restrictions | Create restrictions (draft for documents). | flt.restrictions:C | RestrictionCreate → 201 RestrictionRead; 409 DUPLICATE_*, 422. |
| API-FLT-020 | GET | /api/v1/restrictions/{id} | Get one restrictions with lines and links. | flt.restrictions:V | → 200 RestrictionRead; 404. |
| API-FLT-021 | PATCH | /api/v1/restrictions/{id} | Update restrictions (draft/editable fields only). | flt.restrictions:U | RestrictionUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FLT-022 | GET | /api/v1/restrictions/{id}/history | Read-only view "history" of restrictions. | flt.restrictions:V | Query parameters → 200 HistoryResponse. |

### 15.5 M04 Timetables and departures Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-SCH-001 | GET | /api/v1/calendars | List calendars (paged, filtered, sorted, scoped). | sch.calendars:V | Query: page, page_size, sort, filter, q → 200 Page[CalendarListItem]; 401/403/422. |
| API-SCH-002 | POST | /api/v1/calendars | Create calendars (draft for documents). | sch.calendars:C | CalendarCreate → 201 CalendarRead; 409 DUPLICATE_*, 422. |
| API-SCH-003 | GET | /api/v1/calendars/{id} | Get one calendars with lines and links. | sch.calendars:V | → 200 CalendarRead; 404. |
| API-SCH-004 | PATCH | /api/v1/calendars/{id} | Update calendars (draft/editable fields only). | sch.calendars:U | CalendarUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-SCH-005 | GET | /api/v1/calendars/{id}/history | Read-only view "history" of calendars. | sch.calendars:V | Query parameters → 200 HistoryResponse. |
| API-SCH-006 | GET | /api/v1/exceptions | List exceptions (paged, filtered, sorted, scoped). | sch.exceptions:V | Query: page, page_size, sort, filter, q → 200 Page[ExceptionListItem]; 401/403/422. |
| API-SCH-007 | POST | /api/v1/exceptions | Create exceptions (draft for documents). | sch.exceptions:C | ExceptionCreate → 201 ExceptionRead; 409 DUPLICATE_*, 422. |
| API-SCH-008 | GET | /api/v1/exceptions/{id} | Get one exceptions with lines and links. | sch.exceptions:V | → 200 ExceptionRead; 404. |
| API-SCH-009 | PATCH | /api/v1/exceptions/{id} | Update exceptions (draft/editable fields only). | sch.exceptions:U | ExceptionUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-SCH-010 | GET | /api/v1/exceptions/{id}/history | Read-only view "history" of exceptions. | sch.exceptions:V | Query parameters → 200 HistoryResponse. |
| API-SCH-011 | GET | /api/v1/trips | List trips (paged, filtered, sorted, scoped). | sch.trips:V | Query: page, page_size, sort, filter, q → 200 Page[TripListItem]; 401/403/422. |
| API-SCH-012 | POST | /api/v1/trips | Create trips (draft for documents). | sch.trips:C | TripCreate → 201 TripRead; 409 DUPLICATE_*, 422. |

15.5 M04 Timetables and departures Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-SCH-013 | GET | /api/v1/trips/{id} | Get one trips with lines and links. | sch.trips:V | → 200 TripRead; 404. |
| API-SCH-014 | PATCH | /api/v1/trips/{id} | Update trips (draft/editable fields only). | sch.trips:U | TripUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-SCH-015 | POST | /api/v1/trips/{id}/publish | Publish action on trips. | sch.trips:M | PublishRequest (row_version, parameters) → 200 TripRead; 409 INVALID_STATE, 422. |
| API-SCH-016 | POST | /api/v1/trips/{id}/cancel | Cancel action on trips. | sch.trips:M | CancelRequest (row_version, reason) → 200 TripRead; 409 INVALID_STATE / ALREADY_BOARDED, 422. Idempotency-Key. |
| API-SCH-017 | GET | /api/v1/trips/search | Read-only view "search" of trips. | Public (published trips only) | Origin, destination, pickup-local date and count → 200 published trip summaries; 422. |
| API-SCH-018 | GET | /api/v1/trips/{id}/history | Read-only view "history" of trips. | sch.trips:V | Query parameters → 200 HistoryResponse. |
| API-SCH-019 | GET | /api/v1/trips/{id}/availability | Read-only view "availability" of trips. | Public (seat states only) | Query parameters → 200 AvailabilityResponse. |
| API-SCH-020 | GET | /api/v1/trip-calls | List trip calls (paged, filtered, sorted, scoped). | sch.trip_calls:V | Query: page, page_size, sort, filter, q → 200 Page[TripCallListItem]; 401/403/422. |
| API-SCH-021 | POST | /api/v1/trip-calls | Create trip calls (draft for documents). | sch.trip_calls:C | TripCallCreate → 201 TripCallRead; 409 DUPLICATE_*, 422. |
| API-SCH-022 | GET | /api/v1/trip-calls/{id} | Get one trip calls with lines and links. | sch.trip_calls:V | → 200 TripCallRead; 404. |
| API-SCH-023 | PATCH | /api/v1/trip-calls/{id} | Update trip calls (draft/editable fields only). | sch.trip_calls:U | TripCallUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-SCH-024 | GET | /api/v1/trip-calls/{id}/history | Read-only view "history" of trip calls. | sch.trip_calls:V | Query parameters → 200 HistoryResponse. |

### 15.6 M05 Fares and quotations Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FAR-001 | GET | /api/v1/fare-rules | List fare rules (paged, filtered, sorted, scoped). | far.fare_rules:V | Query: page, page_size, sort, filter, q → 200 Page[FareRuleListItem]; 401/403/422. |
| API-FAR-002 | POST | /api/v1/fare-rules | Create fare rules (draft for documents). | far.fare_rules:C | FareRuleCreate → 201 FareRuleRead; 409 DUPLICATE_*, 422. |
| API-FAR-003 | GET | /api/v1/fare-rules/{id} | Get one fare rules with lines and links. | far.fare_rules:V | → 200 FareRuleRead; 404. |
| API-FAR-004 | PATCH | /api/v1/fare-rules/{id} | Update fare rules (draft/editable fields only). | far.fare_rules:U | FareRuleUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FAR-005 | GET | /api/v1/fare-rules/{id}/history | Read-only view "history" of fare rules. | far.fare_rules:V | Query parameters → 200 HistoryResponse. |
| API-FAR-006 | GET | /api/v1/promotions | List promotions (paged, filtered, sorted, scoped). | far.promotions:V | Query: page, page_size, sort, filter, q → 200 Page[PromotionListItem]; 401/403/422. |
| API-FAR-007 | POST | /api/v1/promotions | Create promotions (draft for documents). | far.promotions:C | PromotionCreate → 201 PromotionRead; 409 DUPLICATE_*, 422. |
| API-FAR-008 | GET | /api/v1/promotions/{id} | Get one promotions with lines and links. | far.promotions:V | → 200 PromotionRead; 404. |
| API-FAR-009 | PATCH | /api/v1/promotions/{id} | Update promotions (draft/editable fields only). | far.promotions:U | PromotionUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FAR-010 | GET | /api/v1/promotions/{id}/history | Read-only view "history" of promotions. | far.promotions:V | Query parameters → 200 HistoryResponse. |
| API-FAR-011 | GET | /api/v1/fee-rules | List fee rules (paged, filtered, sorted, scoped). | far.fee_rules:V | Query: page, page_size, sort, filter, q → 200 Page[FeeRuleListItem]; 401/403/422. |
| API-FAR-012 | POST | /api/v1/fee-rules | Create fee rules (draft for documents). | far.fee_rules:C | FeeRuleCreate → 201 FeeRuleRead; 409 DUPLICATE_*, 422. |

15.6 M05 Fares and quotations Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FAR-013 | GET | /api/v1/fee-rules/{id} | Get one fee rules with lines and links. | far.fee_rules:V | → 200 FeeRuleRead; 404. |
| API-FAR-014 | PATCH | /api/v1/fee-rules/{id} | Update fee rules (draft/editable fields only). | far.fee_rules:U | FeeRuleUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FAR-015 | GET | /api/v1/fee-rules/{id}/history | Read-only view "history" of fee rules. | far.fee_rules:V | Query parameters → 200 HistoryResponse. |
| API-FAR-016 | GET | /api/v1/quotes | List quotes (paged, filtered, sorted, scoped). | far.quotes:V | Query: page, page_size, sort, filter, q → 200 Page[QuoteListItem]; 401/403/422. |
| API-FAR-017 | GET | /api/v1/quotes/{id} | Get one quotes with lines and links. | far.quotes:V | → 200 QuoteRead; 404. |
| API-FAR-018 | POST | /api/v1/quotes/price | Price action on quotes. | far.quotes:M | PriceRequest (row_version, parameters) → 200 QuoteRead; 409 INVALID_STATE, 422. |
| API-FAR-019 | GET | /api/v1/quotes/{id}/history | Read-only view "history" of quotes. | far.quotes:V | Query parameters → 200 HistoryResponse. |

### 15.7 M06 Availability and seat holds Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-INV-001 | GET | /api/v1/leg-inventory | List leg inventory (paged, filtered, sorted, scoped). | inv.leg_inventory:V | Query: page, page_size, sort, filter, q → 200 Page[LegInventoryListItem]; 401/403/422. |
| API-INV-002 | GET | /api/v1/leg-inventory/{id} | Get one leg inventory with lines and links. | inv.leg_inventory:V | → 200 LegInventoryRead; 404. |
| API-INV-003 | GET | /api/v1/holds | List holds (paged, filtered, sorted, scoped). | inv.holds:V | Query: page, page_size, sort, filter, q → 200 Page[HoldListItem]; 401/403/422. |
| API-INV-004 | GET | /api/v1/holds/{id} | Get one holds with lines and links. | inv.holds:V | → 200 HoldRead; 404. |
| API-INV-005 | POST | /api/v1/holds/{id}/release | Release action on holds. | inv.holds:M | ReleaseRequest (row_version, parameters) → 200 HoldRead; 409 INVALID_STATE, 422. Idempotency-Key. |
| API-INV-006 | POST | /api/v1/holds/{id}/expire | Expire action on holds. | inv.holds:M | ExpireRequest (row_version, parameters) → 200 HoldRead; 409 INVALID_STATE, 422. |
| API-INV-007 | POST | /api/v1/holds/acquire | Atomically claim all requested seat-legs until the returned expiry. | inv.holds:M | AcquireHoldRequest → 201 HoldRead; 409 SEAT_UNAVAILABLE / STALE_LAYOUT / KEY_MISMATCH; 422. Idempotency-Key. |
| API-INV-008 | GET | /api/v1/holds/{id}/history | Read-only view "history" of holds. | inv.holds:V | Query parameters → 200 HistoryResponse. |
| API-INV-009 | GET | /api/v1/hold-items | List hold items (paged, filtered, sorted, scoped). | inv.hold_items:V | Query: page, page_size, sort, filter, q → 200 Page[HoldItemListItem]; 401/403/422. |
| API-INV-010 | GET | /api/v1/hold-items/{id} | Get one hold items with lines and links. | inv.hold_items:V | → 200 HoldItemRead; 404. |
| API-INV-011 | GET | /api/v1/inventory-events | List inventory events (paged, filtered, sorted, scoped). | inv.inventory_events:V | Query: page, page_size, sort, filter, q → 200 Page[InventoryEventListItem]; 401/403/422. |
| API-INV-012 | GET | /api/v1/inventory-events/{id} | Get one inventory events with lines and links. | inv.inventory_events:V | → 200 InventoryEventRead; 404. |

### 15.8 M07 Passenger identity and contact Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-CUS-001 | GET | /api/v1/accounts | List accounts (paged, filtered, sorted, scoped). | cus.accounts:V | Query: page, page_size, sort, filter, q → 200 Page[AccountListItem]; 401/403/422. |
| API-CUS-002 | POST | /api/v1/accounts | Create accounts (draft for documents). | cus.accounts:C | AccountCreate → 201 AccountRead; 409 DUPLICATE_*, 422. |
| API-CUS-003 | GET | /api/v1/accounts/{id} | Get one accounts with lines and links. | cus.accounts:V | → 200 AccountRead; 404. |
| API-CUS-004 | PATCH | /api/v1/accounts/{id} | Update accounts (draft/editable fields only). | cus.accounts:U | AccountUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CUS-005 | POST | /api/v1/accounts/{id}/verify | Verify action on accounts. | cus.accounts:M | VerifyRequest (row_version, parameters) → 200 AccountRead; 409 INVALID_STATE, 422. |
| API-CUS-006 | GET | /api/v1/accounts/{id}/history | Read-only view "history" of accounts. | cus.accounts:V | Query parameters → 200 HistoryResponse. |
| API-CUS-007 | GET | /api/v1/travelers | List travelers (paged, filtered, sorted, scoped). | cus.travelers:V | Query: page, page_size, sort, filter, q → 200 Page[TravelerListItem]; 401/403/422. |
| API-CUS-008 | POST | /api/v1/travelers | Create travelers (draft for documents). | cus.travelers:C | TravelerCreate → 201 TravelerRead; 409 DUPLICATE_*, 422. |
| API-CUS-009 | GET | /api/v1/travelers/{id} | Get one travelers with lines and links. | cus.travelers:V | → 200 TravelerRead; 404. |
| API-CUS-010 | PATCH | /api/v1/travelers/{id} | Update travelers (draft/editable fields only). | cus.travelers:U | TravelerUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CUS-011 | GET | /api/v1/travelers/{id}/history | Read-only view "history" of travelers. | cus.travelers:V | Query parameters → 200 HistoryResponse. |
| API-CUS-012 | GET | /api/v1/contacts | List contacts (paged, filtered, sorted, scoped). | cus.contacts:V | Query: page, page_size, sort, filter, q → 200 Page[ContactListItem]; 401/403/422. |

15.8 M07 Passenger identity and contact Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-CUS-013 | POST | /api/v1/contacts | Create contacts (draft for documents). | cus.contacts:C | ContactCreate → 201 ContactRead; 409 DUPLICATE_*, 422. |
| API-CUS-014 | GET | /api/v1/contacts/{id} | Get one contacts with lines and links. | cus.contacts:V | → 200 ContactRead; 404. |
| API-CUS-015 | PATCH | /api/v1/contacts/{id} | Update contacts (draft/editable fields only). | cus.contacts:U | ContactUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CUS-016 | GET | /api/v1/contacts/{id}/history | Read-only view "history" of contacts. | cus.contacts:V | Query parameters → 200 HistoryResponse. |
| API-CUS-017 | GET | /api/v1/preferences | List preferences (paged, filtered, sorted, scoped). | cus.preferences:V | Query: page, page_size, sort, filter, q → 200 Page[PreferenceListItem]; 401/403/422. |
| API-CUS-018 | POST | /api/v1/preferences | Create preferences (draft for documents). | cus.preferences:C | PreferenceCreate → 201 PreferenceRead; 409 DUPLICATE_*, 422. |
| API-CUS-019 | GET | /api/v1/preferences/{id} | Get one preferences with lines and links. | cus.preferences:V | → 200 PreferenceRead; 404. |
| API-CUS-020 | PATCH | /api/v1/preferences/{id} | Update preferences (draft/editable fields only). | cus.preferences:U | PreferenceUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CUS-021 | GET | /api/v1/preferences/{id}/history | Read-only view "history" of preferences. | cus.preferences:V | Query parameters → 200 HistoryResponse. |

### 15.9 M08 Reservations and sales channels Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-BKG-001 | GET | /api/v1/bookings | List bookings (paged, filtered, sorted, scoped). | bkg.bookings:V | Query: page, page_size, sort, filter, q → 200 Page[BookingListItem]; 401/403/422. |
| API-BKG-002 | POST | /api/v1/bookings | Create bookings (draft for documents). | bkg.bookings:C | BookingCreate → 201 BookingRead; 409 DUPLICATE_*, 422. |
| API-BKG-003 | GET | /api/v1/bookings/{id} | Get one bookings with lines and links. | bkg.bookings:V | → 200 BookingRead; 404. |
| API-BKG-004 | PATCH | /api/v1/bookings/{id} | Update bookings (draft/editable fields only). | bkg.bookings:U | BookingUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-BKG-005 | POST | /api/v1/bookings/{id}/confirm | Lock the reservation and claim, verify matching settlement, and convert the hold once. | bkg.bookings:M | ConfirmRequest (row_version, parameters) → 200 BookingRead; 409 INVALID_STATE / HOLD_EXPIRED, 422. Idempotency-Key. |
| API-BKG-006 | POST | /api/v1/bookings/retrieve | Retrieve action on bookings. | bkg.bookings:M | RetrieveRequest (row_version, parameters) → 200 BookingRead; 409 INVALID_STATE, 422. |
| API-BKG-007 | GET | /api/v1/bookings/{id}/history | Read-only view "history" of bookings. | bkg.bookings:V | Query parameters → 200 HistoryResponse. |
| API-BKG-008 | GET | /api/v1/booking-items | List booking items (paged, filtered, sorted, scoped). | bkg.booking_items:V | Query: page, page_size, sort, filter, q → 200 Page[BookingItemListItem]; 401/403/422. |
| API-BKG-009 | GET | /api/v1/booking-items/{id} | Get one booking items with lines and links. | bkg.booking_items:V | → 200 BookingItemRead; 404. |
| API-BKG-010 | GET | /api/v1/counter-sales | List counter sales (paged, filtered, sorted, scoped). | bkg.counter_sales:V | Query: page, page_size, sort, filter, q → 200 Page[CounterSaleListItem]; 401/403/422. |
| API-BKG-011 | GET | /api/v1/counter-sales/{id} | Get one counter sales with lines and links. | bkg.counter_sales:V | → 200 CounterSaleRead; 404. |

15.9 M08 Reservations and sales channels Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-BKG-012 | POST | /api/v1/counter-sales/sell | Sell action on counter sales. | bkg.counter_sales:M | SellRequest (row_version, parameters) → 200 CounterSaleRead; 409 INVALID_STATE / SEAT_UNAVAILABLE, 422. Idempotency-Key. |
| API-BKG-013 | GET | /api/v1/counter-sales/{id}/history | Read-only view "history" of counter sales. | bkg.counter_sales:V | Query parameters → 200 HistoryResponse. |
| API-BKG-014 | GET | /api/v1/booking-events | List booking events (paged, filtered, sorted, scoped). | bkg.booking_events:V | Query: page, page_size, sort, filter, q → 200 Page[BookingEventListItem]; 401/403/422. |
| API-BKG-015 | GET | /api/v1/booking-events/{id} | Get one booking events with lines and links. | bkg.booking_events:V | → 200 BookingEventRead; 404. |

### 15.10 M09 Payments and reconciliation Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-PAY-001 | GET | /api/v1/payment-intents | List payment intents (paged, filtered, sorted, scoped). | pay.payment_intents:V | Query: page, page_size, sort, filter, q → 200 Page[PaymentIntentListItem]; 401/403/422. |
| API-PAY-002 | GET | /api/v1/payment-intents/{id} | Get one payment intents with lines and links. | pay.payment_intents:V | → 200 PaymentIntentRead; 404. |
| API-PAY-003 | POST | /api/v1/payment-intents/initiate | Initiate action on payment intents. | pay.payment_intents:M | StartPaymentRequest → 201 PaymentIntentRead; 409 HOLD_EXPIRED / KEY_MISMATCH; 422. Idempotency-Key. |
| API-PAY-004 | GET | /api/v1/payment-intents/{id}/history | Read-only view "history" of payment intents. | pay.payment_intents:V | Query parameters → 200 HistoryResponse. |
| API-PAY-005 | GET | /api/v1/provider-events | List provider events (paged, filtered, sorted, scoped). | pay.provider_events:V | Query: page, page_size, sort, filter, q → 200 Page[ProviderEventListItem]; 401/403/422. |
| API-PAY-006 | GET | /api/v1/provider-events/{id} | Get one provider events with lines and links. | pay.provider_events:V | → 200 ProviderEventRead; 404. |
| API-PAY-007 | POST | /api/v1/provider-events/ingest | Validate provider identity and record a unique event before reconciliation. | pay.provider_events:M | Authenticated provider notification → 200 durable acknowledgement; 401 / 422. Idempotency-Key. |
| API-PAY-008 | GET | /api/v1/settlements | List settlements (paged, filtered, sorted, scoped). | pay.settlements:V | Query: page, page_size, sort, filter, q → 200 Page[SettlementListItem]; 401/403/422. |
| API-PAY-009 | GET | /api/v1/settlements/{id} | Get one settlements with lines and links. | pay.settlements:V | → 200 SettlementRead; 404. |
| API-PAY-010 | POST | /api/v1/settlements/{id}/reconcile | Reconcile action on settlements. | pay.settlements:M | ReconcileRequest (row_version, parameters) → 200 SettlementRead; 409 INVALID_STATE, 422. |
| API-PAY-011 | GET | /api/v1/reconciliation-cases | List reconciliation cases (paged, filtered, sorted, scoped). | pay.reconciliation_cases:V | Query: page, page_size, sort, filter, q → 200 Page[ReconciliationCaseListItem]; 401/403/422. |

15.10 M09 Payments and reconciliation Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-PAY-012 | POST | /api/v1/reconciliation-cases | Create reconciliation cases (draft for documents). | pay.reconciliation_cases:C | ReconciliationCaseCreate → 201 ReconciliationCaseRead; 409 DUPLICATE_*, 422. |
| API-PAY-013 | GET | /api/v1/reconciliation-cases/{id} | Get one reconciliation cases with lines and links. | pay.reconciliation_cases:V | → 200 ReconciliationCaseRead; 404. |
| API-PAY-014 | PATCH | /api/v1/reconciliation-cases/{id} | Update reconciliation cases (draft/editable fields only). | pay.reconciliation_cases:U | ReconciliationCaseUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-PAY-015 | POST | /api/v1/reconciliation-cases/{id}/resolve | Resolve action on reconciliation cases. | pay.reconciliation_cases:M | ResolveRequest (row_version, parameters) → 200 ReconciliationCaseRead; 409 INVALID_STATE, 422. |
| API-PAY-016 | GET | /api/v1/reconciliation-cases/{id}/history | Read-only view "history" of reconciliation cases. | pay.reconciliation_cases:V | Query parameters → 200 HistoryResponse. |

### 15.11 M10 Ticket issue and verification Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-TKT-001 | GET | /api/v1/tickets | List tickets (paged, filtered, sorted, scoped). | tkt.tickets:V | Query: page, page_size, sort, filter, q → 200 Page[TicketListItem]; 401/403/422. |
| API-TKT-002 | POST | /api/v1/tickets | Create tickets (draft for documents). | tkt.tickets:C | TicketCreate → 201 TicketRead; 409 DUPLICATE_*, 422. |
| API-TKT-003 | GET | /api/v1/tickets/{id} | Get one tickets with lines and links. | tkt.tickets:V | → 200 TicketRead; 404. |
| API-TKT-004 | PATCH | /api/v1/tickets/{id} | Update tickets (draft/editable fields only). | tkt.tickets:U | TicketUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-TKT-005 | POST | /api/v1/tickets/{id}/issue | Issue action on tickets. | tkt.tickets:M | IssueRequest (row_version, parameters) → 200 TicketRead; 409 INVALID_STATE, 422. Idempotency-Key. |
| API-TKT-006 | POST | /api/v1/tickets/{id}/reissue | Reissue action on tickets. | tkt.tickets:M | ReissueRequest (row_version, parameters) → 200 TicketRead; 409 INVALID_STATE, 422. |
| API-TKT-007 | GET | /api/v1/tickets/{id}/history | Read-only view "history" of tickets. | tkt.tickets:V | Query parameters → 200 HistoryResponse. |
| API-TKT-008 | GET | /api/v1/ticket-tokens | List ticket tokens (paged, filtered, sorted, scoped). | tkt.ticket_tokens:V | Query: page, page_size, sort, filter, q → 200 Page[TicketTokenListItem]; 401/403/422. |
| API-TKT-009 | GET | /api/v1/ticket-tokens/{id} | Get one ticket tokens with lines and links. | tkt.ticket_tokens:V | → 200 TicketTokenRead; 404. |
| API-TKT-010 | POST | /api/v1/ticket-tokens/{id}/verify | Verify action on ticket tokens. | tkt.ticket_tokens:M | VerifyRequest (row_version, parameters) → 200 TicketTokenRead; 409 INVALID_STATE, 422. |
| API-TKT-011 | GET | /api/v1/artifacts | List artifacts (paged, filtered, sorted, scoped). | tkt.artifacts:V | Query: page, page_size, sort, filter, q → 200 Page[ArtifactListItem]; 401/403/422. |
| API-TKT-012 | GET | /api/v1/artifacts/{id} | Get one artifacts with lines and links. | tkt.artifacts:V | → 200 ArtifactRead; 404. |
| API-TKT-013 | POST | /api/v1/artifacts/{id}/download | Download action on artifacts. | tkt.artifacts:V | DownloadRequest (row_version, parameters) → 200 ArtifactRead; 409 INVALID_STATE, 422. |

15.11 M10 Ticket issue and verification Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-TKT-014 | GET | /api/v1/delivery-attempts | List delivery attempts (paged, filtered, sorted, scoped). | tkt.delivery_attempts:V | Query: page, page_size, sort, filter, q → 200 Page[DeliveryAttemptListItem]; 401/403/422. |
| API-TKT-015 | GET | /api/v1/delivery-attempts/{id} | Get one delivery attempts with lines and links. | tkt.delivery_attempts:V | → 200 DeliveryAttemptRead; 404. |
| API-TKT-016 | POST | /api/v1/delivery-attempts/{id}/resend | Resend action on delivery attempts. | tkt.delivery_attempts:M | ResendRequest (row_version, parameters) → 200 DeliveryAttemptRead; 409 INVALID_STATE, 422. |

### 15.12 M11 Cancellation and exchange Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-CHG-001 | GET | /api/v1/policies | List policies (paged, filtered, sorted, scoped). | chg.policies:V | Query: page, page_size, sort, filter, q → 200 Page[PolicieListItem]; 401/403/422. |
| API-CHG-002 | POST | /api/v1/policies | Create policies (draft for documents). | chg.policies:C | PolicieCreate → 201 PolicieRead; 409 DUPLICATE_*, 422. |
| API-CHG-003 | GET | /api/v1/policies/{id} | Get one policies with lines and links. | chg.policies:V | → 200 PolicieRead; 404. |
| API-CHG-004 | PATCH | /api/v1/policies/{id} | Update policies (draft/editable fields only). | chg.policies:U | PolicieUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CHG-005 | GET | /api/v1/policies/{id}/history | Read-only view "history" of policies. | chg.policies:V | Query parameters → 200 HistoryResponse. |
| API-CHG-006 | GET | /api/v1/cancellations | List cancellations (paged, filtered, sorted, scoped). | chg.cancellations:V | Query: page, page_size, sort, filter, q → 200 Page[CancellationListItem]; 401/403/422. |
| API-CHG-007 | POST | /api/v1/cancellations | Create cancellations (draft for documents). | chg.cancellations:C | CancellationCreate → 201 CancellationRead; 409 DUPLICATE_*, 422. |
| API-CHG-008 | GET | /api/v1/cancellations/{id} | Get one cancellations with lines and links. | chg.cancellations:V | → 200 CancellationRead; 404. |
| API-CHG-009 | PATCH | /api/v1/cancellations/{id} | Update cancellations (draft/editable fields only). | chg.cancellations:U | CancellationUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CHG-010 | POST | /api/v1/cancellations/{id}/cancel | Cancel action on cancellations. | chg.cancellations:M | CancelRequest (row_version, reason) → 200 CancellationRead; 409 INVALID_STATE / ALREADY_BOARDED, 422. Idempotency-Key. |
| API-CHG-011 | GET | /api/v1/cancellations/{id}/history | Read-only view "history" of cancellations. | chg.cancellations:V | Query parameters → 200 HistoryResponse. |
| API-CHG-012 | GET | /api/v1/cancellations/{id}/preview | Read-only view "preview" of cancellations. | chg.cancellations:V | Query parameters → 200 PreviewResponse. |

15.12 M11 Cancellation and exchange Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-CHG-013 | GET | /api/v1/exchanges | List exchanges (paged, filtered, sorted, scoped). | chg.exchanges:V | Query: page, page_size, sort, filter, q → 200 Page[ExchangeListItem]; 401/403/422. |
| API-CHG-014 | POST | /api/v1/exchanges | Create exchanges (draft for documents). | chg.exchanges:C | ExchangeCreate → 201 ExchangeRead; 409 DUPLICATE_*, 422. |
| API-CHG-015 | GET | /api/v1/exchanges/{id} | Get one exchanges with lines and links. | chg.exchanges:V | → 200 ExchangeRead; 404. |
| API-CHG-016 | PATCH | /api/v1/exchanges/{id} | Update exchanges (draft/editable fields only). | chg.exchanges:U | ExchangeUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-CHG-017 | POST | /api/v1/exchanges/{id}/exchange | Exchange action on exchanges. | chg.exchanges:M | ExchangeRequest (row_version, parameters) → 200 ExchangeRead; 409 INVALID_STATE, 422. Idempotency-Key. |
| API-CHG-018 | GET | /api/v1/exchanges/{id}/history | Read-only view "history" of exchanges. | chg.exchanges:V | Query parameters → 200 HistoryResponse. |
| API-CHG-019 | GET | /api/v1/exchanges/{id}/preview | Read-only view "preview" of exchanges. | chg.exchanges:V | Query parameters → 200 PreviewResponse. |
| API-CHG-020 | GET | /api/v1/refunds | List refunds (paged, filtered, sorted, scoped). | chg.refunds:V | Query: page, page_size, sort, filter, q → 200 Page[RefundListItem]; 401/403/422. |
| API-CHG-021 | GET | /api/v1/refunds/{id} | Get one refunds with lines and links. | chg.refunds:V | → 200 RefundRead; 404. |
| API-CHG-022 | POST | /api/v1/refunds/{id}/approve | Approve action on refunds. | chg.refunds:M | ApproveRequest (row_version, parameters) → 200 RefundRead; 409 INVALID_STATE, 422. |
| API-CHG-023 | POST | /api/v1/refunds/{id}/submit | Submit action on refunds. | chg.refunds:M | SubmitRequest (row_version, parameters) → 200 RefundRead; 409 INVALID_STATE, 422. Idempotency-Key. |
| API-CHG-024 | POST | /api/v1/refunds/request | Request action on refunds. | chg.refunds:M | RequestRequest (row_version, parameters) → 200 RefundRead; 409 INVALID_STATE, 422. Idempotency-Key. |

15.12 M11 Cancellation and exchange Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-CHG-025 | GET | /api/v1/refunds/{id}/history | Read-only view "history" of refunds. | chg.refunds:V | Query parameters → 200 HistoryResponse. |

### 15.13 M12 Boarding and manifests Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-BRD-001 | GET | /api/v1/manifests | List manifests (paged, filtered, sorted, scoped). | brd.manifests:V | Query: page, page_size, sort, filter, q → 200 Page[ManifestListItem]; 401/403/422. |
| API-BRD-002 | POST | /api/v1/manifests | Create manifests (draft for documents). | brd.manifests:C | ManifestCreate → 201 ManifestRead; 409 DUPLICATE_*, 422. |
| API-BRD-003 | GET | /api/v1/manifests/{id} | Get one manifests with lines and links. | brd.manifests:V | → 200 ManifestRead; 404. |
| API-BRD-004 | PATCH | /api/v1/manifests/{id} | Update manifests (draft/editable fields only). | brd.manifests:U | ManifestUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-BRD-005 | POST | /api/v1/manifests/generate | Generate action on manifests. | brd.manifests:M | GenerateRequest (row_version, parameters) → 200 ManifestRead; 409 INVALID_STATE, 422. |
| API-BRD-006 | GET | /api/v1/manifests/{id}/history | Read-only view "history" of manifests. | brd.manifests:V | Query parameters → 200 HistoryResponse. |
| API-BRD-007 | GET | /api/v1/device-assignments | List device assignments (paged, filtered, sorted, scoped). | brd.device_assignments:V | Query: page, page_size, sort, filter, q → 200 Page[DeviceAssignmentListItem]; 401/403/422. |
| API-BRD-008 | POST | /api/v1/device-assignments | Create device assignments (draft for documents). | brd.device_assignments:C | DeviceAssignmentCreate → 201 DeviceAssignmentRead; 409 DUPLICATE_*, 422. |
| API-BRD-009 | GET | /api/v1/device-assignments/{id} | Get one device assignments with lines and links. | brd.device_assignments:V | → 200 DeviceAssignmentRead; 404. |
| API-BRD-010 | PATCH | /api/v1/device-assignments/{id} | Update device assignments (draft/editable fields only). | brd.device_assignments:U | DeviceAssignmentUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-BRD-011 | GET | /api/v1/device-assignments/{id}/history | Read-only view "history" of device assignments. | brd.device_assignments:V | Query parameters → 200 HistoryResponse. |
| API-BRD-012 | GET | /api/v1/scans | List scans (paged, filtered, sorted, scoped). | brd.scans:V | Query: page, page_size, sort, filter, q → 200 Page[ScanListItem]; 401/403/422. |

15.13 M12 Boarding and manifests Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-BRD-013 | GET | /api/v1/scans/{id} | Get one scans with lines and links. | brd.scans:V | → 200 ScanRead; 404. |
| API-BRD-014 | POST | /api/v1/scans/board | Verify credential, trip, pickup and current entitlement under a single boarding lock. | brd.scans:M | BoardRequest → 200 BoardingOutcome; 409 ALREADY_BOARDED / INVALID_STATE; 422. Idempotency-Key. |
| API-BRD-015 | GET | /api/v1/boarding-events | List boarding events (paged, filtered, sorted, scoped). | brd.boarding_events:V | Query: page, page_size, sort, filter, q → 200 Page[BoardingEventListItem]; 401/403/422. |
| API-BRD-016 | POST | /api/v1/boarding-events | Create boarding events (draft for documents). | brd.boarding_events:C | BoardingEventCreate → 201 BoardingEventRead; 409 DUPLICATE_*, 422. |
| API-BRD-017 | GET | /api/v1/boarding-events/{id} | Get one boarding events with lines and links. | brd.boarding_events:V | → 200 BoardingEventRead; 404. |
| API-BRD-018 | POST | /api/v1/boarding-events/{id}/correct | Correct action on boarding events. | brd.boarding_events:M | CorrectRequest (row_version, reason) → 200 BoardingEventRead; 409 INVALID_STATE, 422. |
| API-BRD-019 | GET | /api/v1/boarding-events/{id}/history | Read-only view "history" of boarding events. | brd.boarding_events:V | Query parameters → 200 HistoryResponse. |

### 15.14 M13 Disruptions and vehicle changes Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-OPS-001 | GET | /api/v1/incidents | List incidents (paged, filtered, sorted, scoped). | ops.incidents:V | Query: page, page_size, sort, filter, q → 200 Page[IncidentListItem]; 401/403/422. |
| API-OPS-002 | POST | /api/v1/incidents | Create incidents (draft for documents). | ops.incidents:C | IncidentCreate → 201 IncidentRead; 409 DUPLICATE_*, 422. |
| API-OPS-003 | GET | /api/v1/incidents/{id} | Get one incidents with lines and links. | ops.incidents:V | → 200 IncidentRead; 404. |
| API-OPS-004 | PATCH | /api/v1/incidents/{id} | Update incidents (draft/editable fields only). | ops.incidents:U | IncidentUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-OPS-005 | POST | /api/v1/incidents/{id}/announce | Announce action on incidents. | ops.incidents:M | AnnounceRequest (row_version, parameters) → 200 IncidentRead; 409 INVALID_STATE, 422. |
| API-OPS-006 | GET | /api/v1/incidents/{id}/history | Read-only view "history" of incidents. | ops.incidents:V | Query parameters → 200 HistoryResponse. |
| API-OPS-007 | GET | /api/v1/swaps | List swaps (paged, filtered, sorted, scoped). | ops.swaps:V | Query: page, page_size, sort, filter, q → 200 Page[SwapListItem]; 401/403/422. |
| API-OPS-008 | POST | /api/v1/swaps | Create swaps (draft for documents). | ops.swaps:C | SwapCreate → 201 SwapRead; 409 DUPLICATE_*, 422. |
| API-OPS-009 | GET | /api/v1/swaps/{id} | Get one swaps with lines and links. | ops.swaps:V | → 200 SwapRead; 404. |
| API-OPS-010 | PATCH | /api/v1/swaps/{id} | Update swaps (draft/editable fields only). | ops.swaps:U | SwapUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-OPS-011 | POST | /api/v1/swaps/{id}/apply | Apply action on swaps. | ops.swaps:M | ApplyRequest (row_version, parameters) → 200 SwapRead; 409 INVALID_STATE, 422. |
| API-OPS-012 | GET | /api/v1/swaps/{id}/history | Read-only view "history" of swaps. | ops.swaps:V | Query parameters → 200 HistoryResponse. |
| API-OPS-013 | GET | /api/v1/reaccommodations | List reaccommodations (paged, filtered, sorted, scoped). | ops.reaccommodations:V | Query: page, page_size, sort, filter, q → 200 Page[ReaccommodationListItem]; 401/403/422. |

15.14 M13 Disruptions and vehicle changes Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-OPS-014 | POST | /api/v1/reaccommodations | Create reaccommodations (draft for documents). | ops.reaccommodations:C | ReaccommodationCreate → 201 ReaccommodationRead; 409 DUPLICATE_*, 422. |
| API-OPS-015 | GET | /api/v1/reaccommodations/{id} | Get one reaccommodations with lines and links. | ops.reaccommodations:V | → 200 ReaccommodationRead; 404. |
| API-OPS-016 | PATCH | /api/v1/reaccommodations/{id} | Update reaccommodations (draft/editable fields only). | ops.reaccommodations:U | ReaccommodationUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-OPS-017 | POST | /api/v1/reaccommodations/{id}/accept | Accept action on reaccommodations. | ops.reaccommodations:M | AcceptRequest (row_version, parameters) → 200 ReaccommodationRead; 409 INVALID_STATE, 422. |
| API-OPS-018 | GET | /api/v1/reaccommodations/{id}/history | Read-only view "history" of reaccommodations. | ops.reaccommodations:V | Query parameters → 200 HistoryResponse. |
| API-OPS-019 | GET | /api/v1/notices | List notices (paged, filtered, sorted, scoped). | ops.notices:V | Query: page, page_size, sort, filter, q → 200 Page[NoticeListItem]; 401/403/422. |
| API-OPS-020 | POST | /api/v1/notices | Create notices (draft for documents). | ops.notices:C | NoticeCreate → 201 NoticeRead; 409 DUPLICATE_*, 422. |
| API-OPS-021 | GET | /api/v1/notices/{id} | Get one notices with lines and links. | ops.notices:V | → 200 NoticeRead; 404. |
| API-OPS-022 | PATCH | /api/v1/notices/{id} | Update notices (draft/editable fields only). | ops.notices:U | NoticeUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-OPS-023 | POST | /api/v1/notices/{id}/dispatch | Dispatch action on notices. | ops.notices:M | DispatchRequest (row_version, parameters) → 200 NoticeRead; 409 INVALID_STATE, 422. |
| API-OPS-024 | GET | /api/v1/notices/{id}/history | Read-only view "history" of notices. | ops.notices:V | Query parameters → 200 HistoryResponse. |

### 15.15 M14 Cash shifts and accounting export Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FIN-001 | GET | /api/v1/shifts | List shifts (paged, filtered, sorted, scoped). | fin.shifts:V | Query: page, page_size, sort, filter, q → 200 Page[ShiftListItem]; 401/403/422. |
| API-FIN-002 | POST | /api/v1/shifts | Create shifts (draft for documents). | fin.shifts:C | ShiftCreate → 201 ShiftRead; 409 DUPLICATE_*, 422. |
| API-FIN-003 | GET | /api/v1/shifts/{id} | Get one shifts with lines and links. | fin.shifts:V | → 200 ShiftRead; 404. |
| API-FIN-004 | PATCH | /api/v1/shifts/{id} | Update shifts (draft/editable fields only). | fin.shifts:U | ShiftUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FIN-005 | POST | /api/v1/shifts/{id}/close | Close action on shifts. | fin.shifts:M | CloseRequest (row_version, parameters) → 200 ShiftRead; 409 INVALID_STATE, 422. |
| API-FIN-006 | POST | /api/v1/shifts/open | Open action on shifts. | fin.shifts:M | OpenRequest (row_version, parameters) → 200 ShiftRead; 409 INVALID_STATE, 422. |
| API-FIN-007 | GET | /api/v1/shifts/{id}/history | Read-only view "history" of shifts. | fin.shifts:V | Query parameters → 200 HistoryResponse. |
| API-FIN-008 | GET | /api/v1/cash-movements | List cash movements (paged, filtered, sorted, scoped). | fin.cash_movements:V | Query: page, page_size, sort, filter, q → 200 Page[CashMovementListItem]; 401/403/422. |
| API-FIN-009 | GET | /api/v1/cash-movements/{id} | Get one cash movements with lines and links. | fin.cash_movements:V | → 200 CashMovementRead; 404. |
| API-FIN-010 | POST | /api/v1/cash-movements/{id}/reverse | Reverse action on cash movements. | fin.cash_movements:M | ReverseRequest (row_version, reason) → 200 CashMovementRead; 409 INVALID_STATE, 422. |
| API-FIN-011 | GET | /api/v1/closings | List closings (paged, filtered, sorted, scoped). | fin.closings:V | Query: page, page_size, sort, filter, q → 200 Page[ClosingListItem]; 401/403/422. |
| API-FIN-012 | POST | /api/v1/closings | Create closings (draft for documents). | fin.closings:C | ClosingCreate → 201 ClosingRead; 409 DUPLICATE_*, 422. |
| API-FIN-013 | GET | /api/v1/closings/{id} | Get one closings with lines and links. | fin.closings:V | → 200 ClosingRead; 404. |

15.15 M14 Cash shifts and accounting export Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-FIN-014 | PATCH | /api/v1/closings/{id} | Update closings (draft/editable fields only). | fin.closings:U | ClosingUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-FIN-015 | POST | /api/v1/closings/{id}/review | Review action on closings. | fin.closings:M | ReviewRequest (row_version, reason) → 200 ClosingRead; 409 INVALID_STATE, 422. |
| API-FIN-016 | GET | /api/v1/closings/{id}/history | Read-only view "history" of closings. | fin.closings:V | Query parameters → 200 HistoryResponse. |
| API-FIN-017 | GET | /api/v1/journal-exports | List journal exports (paged, filtered, sorted, scoped). | fin.journal_exports:V | Query: page, page_size, sort, filter, q → 200 Page[JournalExportListItem]; 401/403/422. |
| API-FIN-018 | GET | /api/v1/journal-exports/{id} | Get one journal exports with lines and links. | fin.journal_exports:V | → 200 JournalExportRead; 404. |
| API-FIN-019 | POST | /api/v1/journal-exports/{id}/export | Export action on journal exports. | fin.journal_exports:M | ExportRequest (row_version, parameters) → 200 JournalExportRead / 202 job; 409 INVALID_STATE, 422. |

### 15.16 M15 Audit, reporting and service messages Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-AUD-001 | GET | /api/v1/audit-events | List audit events (paged, filtered, sorted, scoped). | aud.audit_events:V | Query: page, page_size, sort, filter, q → 200 Page[AuditEventListItem]; 401/403/422. |
| API-AUD-002 | GET | /api/v1/audit-events/{id} | Get one audit events with lines and links. | aud.audit_events:V | → 200 AuditEventRead; 404. |
| API-AUD-003 | GET | /api/v1/report-runs | List report runs (paged, filtered, sorted, scoped). | aud.report_runs:V | Query: page, page_size, sort, filter, q → 200 Page[ReportRunListItem]; 401/403/422. |
| API-AUD-004 | POST | /api/v1/report-runs | Create report runs (draft for documents). | aud.report_runs:C | ReportRunCreate → 201 ReportRunRead; 409 DUPLICATE_*, 422. |
| API-AUD-005 | GET | /api/v1/report-runs/{id} | Get one report runs with lines and links. | aud.report_runs:V | → 200 ReportRunRead; 404. |
| API-AUD-006 | PATCH | /api/v1/report-runs/{id} | Update report runs (draft/editable fields only). | aud.report_runs:U | ReportRunUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-AUD-007 | POST | /api/v1/report-runs/{id}/run | Run action on report runs. | aud.report_runs:M | RunRequest (row_version, parameters) → 200 ReportRunRead / 202 job; 409 INVALID_STATE, 422. |
| API-AUD-008 | GET | /api/v1/report-runs/{id}/history | Read-only view "history" of report runs. | aud.report_runs:V | Query parameters → 200 HistoryResponse. |
| API-AUD-009 | GET | /api/v1/messages | List messages (paged, filtered, sorted, scoped). | aud.messages:V | Query: page, page_size, sort, filter, q → 200 Page[MessageListItem]; 401/403/422. |
| API-AUD-010 | GET | /api/v1/messages/{id} | Get one messages with lines and links. | aud.messages:V | → 200 MessageRead; 404. |
| API-AUD-011 | POST | /api/v1/messages/{id}/dispatch | Dispatch action on messages. | aud.messages:M | DispatchRequest (row_version, parameters) → 200 MessageRead; 409 INVALID_STATE, 422. |
| API-AUD-012 | GET | /api/v1/imports | List imports (paged, filtered, sorted, scoped). | aud.imports:V | Query: page, page_size, sort, filter, q → 200 Page[ImportListItem]; 401/403/422. |

15.16 M15 Audit, reporting and service messages Endpoints

| API ID | Method | Endpoint URL | Description | Permission | Request / Response and Status Codes |
| --- | --- | --- | --- | --- | --- |
| API-AUD-013 | POST | /api/v1/imports | Create imports (draft for documents). | aud.imports:C | ImportCreate → 201 ImportRead; 409 DUPLICATE_*, 422. |
| API-AUD-014 | GET | /api/v1/imports/{id} | Get one imports with lines and links. | aud.imports:V | → 200 ImportRead; 404. |
| API-AUD-015 | PATCH | /api/v1/imports/{id} | Update imports (draft/editable fields only). | aud.imports:U | ImportUpdate + row_version → 200; 409 STALE_VERSION/INVALID_STATE, 422. |
| API-AUD-016 | POST | /api/v1/imports/{id}/validate | Validate action on imports. | aud.imports:M | ValidateRequest (row_version, parameters) → 200 ImportRead; 409 INVALID_STATE, 422. |
| API-AUD-017 | POST | /api/v1/imports/{id}/commit | Commit action on imports. | aud.imports:M | CommitRequest (row_version, parameters) → 200 ImportRead / 202 job; 409 INVALID_STATE, 422. Idempotency-Key. |
| API-AUD-018 | GET | /api/v1/imports/{id}/history | Read-only view "history" of imports. | aud.imports:V | Query parameters → 200 HistoryResponse. |

### 15.17 Example purchase and boarding

A passenger searches published service T01 from occurrence 1 to 3, requests two seats and receives a USD 24 quote. A ten-minute hold created at 09:00 the day before travel expires at 09:10. A verified capture of USD 24 at 09:08 consumes four leg claims and enqueues two tickets. The response to a repeated success event references the same booking OB7K4M.

| Alternative | HTTP / outcome | Committed effect |
| --- | --- | --- |
| Capture observed at exactly 09:10, claims expired | Callback acknowledged after durable receipt; reconciliation pending | One captured amount, zero newly issued tickets |
| Incorrect expected USD amount or currency | Record mismatch and quarantine | Zero confirmed claims |
| Two connected scans of the current token | One accepted, one duplicate | One boarding event that counts toward load |

### Checkout response and operation contract

| Operation | Request evidence | Success | Conflict or retry rule |
| --- | --- | --- | --- |
| GET /api/v1/trips/search | origin, destination, pickup-local date, traveler count | 200 with departure IDs, occurrence pair, display times, currency and starting fare | An empty match is a 200 empty collection. |
| POST /api/v1/holds/acquire | scoped session, quote, seats, occurrence range, layout revision and Idempotency-Key | 201 with hold ID, expiry UTC, seat claims and total | 409 for occupied legs, stale layout or a changed payload under the same key. |
| POST /api/v1/payment-intents/initiate | booking ID, hold ID, tender and operation key | 201 pending intent or previously saved response | On timeout consult the existing intent before starting any new payment. |
| POST /api/v1/provider-events/ingest | authenticated provider event, merchant, reference, amount, currency | 200 acknowledgement after durable receipt | A duplicate event keeps the previous outcome. Unmatched funds remain reconcilable. |
| POST /api/v1/scans/board | trip and call IDs, device session, opaque credential, operation key | 200 accepted scan with traveler display label and seat | Duplicate, superseded, wrong-stop and wrong-trip results cannot create a second boarding. |

# 16. Role and Permission Matrix

Module grants are ceilings. Resource, command, operator, station, trip, passenger ownership and service-principal predicates in Section 16 are mandatory.

### 16.1 Roles

| Code | Role | Description |
| --- | --- | --- |
| ADM | Operator administrator | Operator administrator duties within assigned operator and station. |
| PLAN | Service planner | Service planner duties within assigned operator and station. |
| PRICE | Pricing manager | Pricing manager duties within assigned operator and station. |
| DISP | Dispatcher | Dispatcher duties within assigned operator and station. |
| CARE | Customer support | Customer support duties within assigned operator and station. |
| AGENT | Counter agent | Counter agent duties within assigned operator and station. |
| FIN | Finance officer | Finance officer duties within assigned operator and station. |
| CREW | Boarding crew | Boarding crew duties within assigned operator and station. |
| AUD | Operations auditor | Operations auditor duties within assigned operator and station. |
| PAX | Passenger or verified guest | Own reservations only. Guest scope expires after the verified journey. |
| SYS | Scoped service worker | Event-specific service principal restricted by producer and tenant. |
| SUP | Station supervisor | Independent review of financial exceptions and station overrides. |

### 16.2 Role-by-Module Permission Matrix

| Role | IAM | NET | FLT | SCH | FAR | INV | CUS | BKG | PAY | TKT | CHG | BRD | OPS | FIN | AUD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Operator administrator | VCUM | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Service planner | — | VCUM | VCUM | VCUM | — | — | — | — | — | — | — | — | — | — | — |
| Pricing manager | — | — | — | — | VCUM | — | — | — | — | — | — | — | — | — | — |
| Dispatcher | — | — | — | — | — | VCUM | — | — | — | — | — | — | VCUM | — | — |
| Customer support | — | — | — | — | — | — | VCUM | V | — | — | VCUM | — | — | — | — |
| Counter agent | — | V | V | V | VM | VM | — | VCUM | — | V | — | — | — | VM | — |
| Finance officer | — | — | — | — | — | — | — | — | VCUM | — | VM | — | — | VCUM | — |
| Boarding crew | — | — | — | — | — | — | — | — | — | V | — | VCUM | — | — | — |
| Operations auditor | — | — | — | — | — | — | — | — | — | — | — | — | — | — | VCUM |
| Passenger or verified guest | — | — | — | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | — | — | — | — |
| Scoped service worker | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM | VCUM |
| Station supervisor | — | — | — | — | — | — | — | VCUM | — | — | VCUM | VCUM | VCUM | VCUM | — |

Permission catalogue. The backend defines 173 permission codes (one per resource and action letter used by an endpoint). Examples: bkg.bookings:V, brd.scans:M. The full list is generated from the API inventory (Appendix D) and seeded by migration.

### 16.3 Resource and ownership permissions

The module matrix is a ceiling. Passengers may search published trips, price itineraries, acquire or release their own holds, initiate payment, retrieve their own bookings, download their active tickets and request eligible changes. Unlisted passenger actions are denied. They cannot set prices, issue credentials, change payment status, view other travelers or approve a refund. Guest access requires contact verification and an action-bound session.

### 16.4 Separation of duties

Counter agents sell and take cash only on their assigned open shift. Crew can view assigned manifests and board passengers at the selected pickup; a supervisor authorizes reversals. Planners publish routes and timetables. Finance approvers must be independent of restricted refund and cash-variance requesters. Tenant administrators have no automatic right to read passenger exports.

### 16.5 Worker privileges

Machine-only commands include ingestion of provider events, applying verified captures, expiry sweeps, ticket issuance and export posting. Bind each principal to its tenant, producer and permitted command. Transport-level authentication is distinct from application permission.

# 17. Data Validation Rules

The destination occurrence must follow the pickup on the same trip revision. Every traveler must be assigned a sellable seat on every required leg. Validate contact details against the chosen channel, keep original Unicode spelling and require only operator-approved identity fields. Compute totals server-side. Reject negative seat counts, unsupported currencies, impossible time ranges, self-approval and mismatched capture references.

# 18. Error Handling

| Condition | Response | User or operator recovery |
| --- | --- | --- |
| Seat changed since search | 409 SEAT_UNAVAILABLE | Refresh seat list; group acquisition has no partial result. |
| Hold expired | 409 HOLD_EXPIRED | Obtain a fresh quote and hold. Display the prior payment status. |
| Payment status uncertain | Pending with reference | Poll status; finance resolves unknown or duplicate provider outcomes. |
| Wrong trip, stop or revision | Denied scan with reason | Direct traveler to the correct gate or supervised lookup. |
| Unauthorized booking | Masked not-found result | Repeat verified retrieval without disclosing existence. |
| Dispatch worker unavailable | Booking remains confirmed | Queue delivery and provide authenticated ticket download. |

# 19. Security Requirements

Verify permissions with two operators, two stations, a passenger with multiple travelers, an unrelated passenger, and a crew device assigned to another trip. Log financial and boarding decisions without revealing reusable credentials.

| SEC ID | Category | Attribute | Measurable Requirement Specification |
| --- | --- | --- | --- |
| SEC-01 | Authorization | Tenant boundary | Derive operator from the verified context and enforce PostgreSQL row-level policies on tenant-owned data. |
| SEC-02 | Authorization | Station scope | Restrict cash drawers, counter sales and close reports to assigned stations and duties. |
| SEC-03 | Authorization | Trip scope | A boarding principal can retrieve only the manifest for its assigned trip and effective shift. |
| SEC-04 | Authorization | Passenger ownership | Require current account ownership or scoped guest proof before retrieval, cancellation, exchange or ticket download. |
| SEC-05 | Authorization | Finance separation | Reject approval by the person who requested a restricted refund or initiated a variance override. |
| SEC-06 | Authorization | Command permissions | Restrict provider ingestion, ticket issuance, hold expiry and export writes to specifically authorized service identities. |
| SEC-07 | Authentication | Staff MFA | Require a second factor for operator administration, finance approval and supervisor override. |
| SEC-08 | Authentication | Guest challenge | Bind a short-lived, rate-limited retrieval challenge to booking, contact and intended action. |
| SEC-09 | Authentication | Credential rotation | Revoke refresh-token families on replay and expire sessions after configured inactivity. |
| SEC-10 | Authentication | Session revocation | Invalidate staff and scanner access when assignments expire or devices are disabled. |
| SEC-11 | Payment | Hosted tender | Collect card or wallet credentials only through a selected provider's hosted interface. Store merchant references and settlement evidence. |
| SEC-12 | Payment | Callback identity | Authenticate provider notifications, check expected merchant and currency, and persist their external event IDs uniquely. |
| SEC-13 | Payment | Replay mismatch | Reject an operation key reused with a different amount, currency, booking or payload digest. |
| SEC-14 | Payment | Refund authorization | Request a provider refund only against an approved source capture with sufficient remaining refundable balance. |
| SEC-15 | Privacy | Public search | Return published availability without traveler identities, booking owners or payment details. |
| SEC-16 | Privacy | Counter masking | Mask contact details outside the authorized retrieval workflow. |
| SEC-17 | Privacy | Ticket token | Exclude contact details and payment references from the boarding credential payload. |

19. Security Requirements

| SEC ID | Category | Attribute | Measurable Requirement Specification |
| --- | --- | --- | --- |
| SEC-18 | Privacy | Notification contents | Send a scoped retrieval link or limited itinerary details appropriate to the approved purpose. |
| SEC-19 | Storage | Private artifacts | Keep ticket PDFs, cash reports and manifests private; issue short-lived URLs only after authorization. |
| SEC-20 | Storage | Retention holds | A hold must prevent destruction of disputed payment and boarding evidence until authorized release. |
| SEC-21 | Integrity | Current revision | Verify current ticket revision, seat, trip and boarding occurrence before accepting a scan. |
| SEC-22 | Integrity | Atomic claims | Enforce database uniqueness per trip, layout seat and leg and validate ownership at release. |
| SEC-23 | Integrity | Audit trail | Append events for seat overrides, cash corrections, refunds and access grants with actor and reason. |
| SEC-24 | Integrity | Input validation | Validate counts, bounds, stop order and currency against server-side reference data on every mutation. |
| SEC-25 | Operations | Transport | Use authenticated encrypted transport for public clients and provider callbacks. |
| SEC-26 | Operations | Key handling | Store ticket verification and provider keys in the deployment secret store; rehearse rotation before launch. |
| SEC-27 | Operations | Rate limits | Apply operator-aware limits to public searches, guest challenges and credential checks without exposing booking existence. |
| SEC-28 | Operations | Log hygiene | Keep passwords, full QR tokens, payment secrets and one-time codes out of logs and analytics. |
| SEC-29 | Operations | Import intake | Validate file type, size, row limits and business references in quarantine before committing a schedule import. |
| SEC-30 | Operations | Recovery isolation | Restrict backup restoration to authorized operators and keep restored passenger records isolated. |

# 20. Reporting Requirements

All reports state operator, authorized station or trip scope, service-date basis, cutoff instant and currency treatment. A passenger count is distinct from a seat-leg count. Count a through traveler once in booking totals and once on each occupied leg in load reporting.

### 20.1 Report Catalogue

| Report ID | Report Title | Domain | Mandatory Parameters | Output Columns and Aggregations |
| --- | --- | --- | --- | --- |
| RPT-01 | Passenger load by leg | Availability and seat holds | Operator, service-date interval, scope and cutoff | origin occurrence, destination occurrence, occupied, sellable, load percent |
| RPT-02 | Sold versus blocked capacity | Availability and seat holds | Operator, service-date interval, scope and cutoff | trip, leg, state, count |
| RPT-03 | Hold conversion | Availability and seat holds | Operator, service-date interval, scope and cutoff | channel, created, consumed, expired, released |
| RPT-04 | Route timetable | Timetables and departures | Operator, service-date interval, scope and cutoff | service date, trip, call, arrival, departure |
| RPT-05 | Sales by channel | Reservations and sales channels | Operator, service-date interval, scope and cutoff | channel, currency, reservations, fare, fees |
| RPT-06 | Capture reconciliation | Payments and reconciliation | Operator, service-date interval, scope and cutoff | provider reference, internal capture, difference, case |
| RPT-07 | Refund control | Cancellation and exchange | Operator, service-date interval, scope and cutoff | policy version, currency, requested, paid, unresolved |
| RPT-08 | Exchange register | Cancellation and exchange | Operator, service-date interval, scope and cutoff | old item, new item, trip, delta |
| RPT-09 | Station pickup list | Boarding and manifests | Operator, service-date interval, scope and cutoff | seat, traveler, boarding stop, state |
| RPT-10 | Boarded and no-show | Boarding and manifests | Operator, service-date interval, scope and cutoff | trip, pickup, boarded, no-show |
| RPT-11 | Vehicle swap exceptions | Disruptions and vehicle changes | Operator, service-date interval, scope and cutoff | old vehicle, new vehicle, affected items, open cases |
| RPT-12 | Disruption reach | Disruptions and vehicle changes | Operator, service-date interval, scope and cutoff | trip, notice revision, sent, pending, failed |
| RPT-13 | Daily cash reconciliation | Cash shifts and accounting export | Operator, service-date interval, scope and cutoff | station, cashier, currency, expected, counted, variance |
| RPT-14 | Privileged action review | Audit, reporting and service messages | Operator, service-date interval, scope and cutoff | actor, station, object, action, reason |
| RPT-15 | Fare performance | Fares and quotations | Operator, service-date interval, scope and cutoff | route, class, currency, quotes, accepted, mean accepted total |

### 20.2 Report Logic, Sources, Permissions and Currency Treatment

| Report ID | Formulas and logic | Source tables | Permission | Grouping and totals | Currency treatment |
| --- | --- | --- | --- | --- | --- |
| RPT-01 | Count confirmed seat-legs per adjacent pair and divide by sellable seat-legs; return null if denominator is zero. | leg_inventory, trip_calls | inv.leg_inventory:V | Per operator and listed dimensions | Operational counts. |
| RPT-02 | Count distinct blocked, held, confirmed and free seat-legs at cutoff, reconciling to physical capacity. | restrictions, leg_inventory | inv.restrictions:V | Per operator and listed dimensions | Operational counts. |
| RPT-03 | Count consumed holds divided by all terminal holds in the creation cohort. | holds, bookings | inv.holds:V | Per operator and listed dimensions | Operational counts. |
| RPT-04 | Order published calls by trip and occurrence, rendering each station-local arrival and departure. | trips, trip_calls | sch.trips:V | Per operator and listed dimensions | Operational counts. |
| RPT-05 | Count distinct confirmed PNRs and sum item fares; add booking fees once per PNR. | bookings, booking_items | bkg.bookings:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |
| RPT-06 | Compare provider capture totals with internal captured amounts by merchant and currency. | payment_intents, settlements, reconciliation_cases | pay.payment_intents:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |
| RPT-07 | Group requested versus paid refunds by tender currency and policy; display unresolved provider status separately. | refunds, cancellations | chg.refunds:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |
| RPT-08 | Trace original and replacement entitlement and signed fare delta for each committed exchange. | exchanges, booking_items | chg.exchanges:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |
| RPT-09 | Filter active tickets by pickup occurrence and authorized trip; exclude riders boarding downstream. | manifests, booking_items, travelers | brd.manifests:V | Per operator and listed dimensions | Operational counts. |
| RPT-10 | Count unique accepted entitlements plus authorized corrections; classify no-show after boarding closes. | scans, tickets, boarding_events | brd.scans:V | Per operator and listed dimensions | Operational counts. |

20.2 Report Logic, Sources, Permissions and Currency Treatment

| Report ID | Formulas and logic | Source tables | Permission | Grouping and totals | Currency treatment |
| --- | --- | --- | --- | --- | --- |
| RPT-11 | Report sold entitlements awaiting compatible replacement or a documented outcome. | swaps, reaccommodations | ops.swaps:V | Per operator and listed dimensions | Operational counts. |
| RPT-12 | Count unique affected recipients by notice revision and delivery outcome. | notices, messages | ops.notices:V | Per operator and listed dimensions | Operational counts. |
| RPT-13 | Opening float plus signed posted movements gives expected cash; variance equals counted less expected. | shifts, cash_movements, closings | fin.shifts:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |
| RPT-14 | Filter overrides, independent approvals and scope changes by actor and event time. | audit_events, staff | aud.audit_events:V | Per operator and listed dimensions | Operational counts. |
| RPT-15 | Compare accepted and expired quotes by itinerary and seat class; sum only within currency. | quotes, bookings | far.quotes:V | Per operator and listed dimensions | Group by ISO currency; retain source rate. |

# 21. Integration Requirements

| ID | Interface | Contract and failure behavior |
| --- | --- | --- |
| INT-01 | Hosted PSP or local wallet adapter | Require unique merchant and event references, authenticated callbacks, amount/currency checks, status lookup and refund reconciliation. Provider selection is pending. |
| INT-02 | SMS and email | Send limited journey information, track callback identity and outcome, and deduplicate by message occurrence. |
| INT-03 | Ticket object storage | Write privately, verify payload digest and authorize a short-lived download for each request. |
| INT-04 | Accounting export | Supply event ID, account, debit/credit, currency and posting date; reconcile each exported currency independently. |
| INT-05 | Scanner and thermal printer | Validate connected scan using current revision; reprint the original ticket snapshot without issuing another entitlement. |

# 22. Acceptance Criteria

Record expected and observed API response, database state, financial event and passenger-facing outcome. Execute monetary, concurrent and access-boundary fixtures with synthetic data.

### 22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-001 | Isolate operators by session tenant | FR-001; BR-IAM-01 | Given two operators with route PP01, each sees only its own route. |
| AC-002 | Suspend new sales independently of existing travel | FR-002; BR-IAM-01 | Suspension blocks new holds and preserves issued tickets. |
| AC-003 | Revoke access when a staff account is disabled | FR-003; BR-IAM-02 | The next protected request from the disabled account is denied. |
| AC-004 | Require a second factor for privileged work | FR-004; BR-IAM-02 | A password alone cannot open refund approval. |
| AC-005 | Restrict counter activity to assigned stations | FR-005 | A PP counter agent cannot settle a BTB till. |
| AC-006 | Expire relief assignments at the scheduled instant | FR-006 | A shift ending at 18:00 grants no access at 18:01. |
| AC-007 | Bind one signed-in principal to each session | FR-007 | A session claiming both a passenger and a staff principal is rejected. |
| AC-008 | Rotate refresh tokens after use | FR-008 | Replaying the old token invalidates its token family. |
| AC-009 | Publish boarding address and local time zone per station | FR-009; BR-NET-01 | Two city terminals display different station codes and boarding addresses. |
| AC-010 | Retire a station from future route creation | FR-010; BR-NET-01 | An issued ticket preserves its original station label. |
| AC-011 | Version a route before changing its stopping pattern | FR-011; BR-NET-02 | An already published trip still references revision 1 after revision 2 is created. |
| AC-012 | Reject duplicate route revision numbers | FR-012; BR-NET-02 | A second revision 2 for the same route code returns a conflict. |
| AC-013 | Distinguish repeated visits to the same station by stop occurrence | FR-013 | A loop visiting PP twice has two different occurrence IDs. |
| AC-014 | Validate boarding and alighting permissions | FR-014 | A drop-off-only stop cannot be selected as origin. |
| AC-015 | Store distance for each consecutive route leg | FR-015 | Three ordered calls produce exactly two leg distances. |
| AC-016 | Reject nonpositive leg distances | FR-016 | A zero-kilometre leg fails publication. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-017 | Version seating layouts used by published departures | FR-017; BR-FLT-01 | Changing row 4 creates a new revision while issued tickets retain their seat IDs. |
| AC-018 | Require unique deck-row-column positions | FR-018; BR-FLT-01 | Two seats assigned the same deck and grid position are rejected. |
| AC-019 | Identify sellable seats separately from aisles and driver space | FR-019; BR-FLT-02 | A 40-seat layout exposes exactly 40 selectable seats and no aisle cells. |
| AC-020 | Preserve leading zeros on seat labels | FR-020; BR-FLT-02 | Seat 01A prints as 01A on the ticket. |
| AC-021 | Validate vehicle capacity against its assigned layout | FR-021 | A 38-place vehicle cannot publish a 40-place sellable layout. |
| AC-022 | Remove unavailable vehicles from future assignment | FR-022 | A vehicle marked unavailable cannot be newly assigned. |
| AC-023 | Block a specific seat over a stated leg range | FR-023 | Blocking 04A on legs 1 and 2 leaves leg 3 sellable. |
| AC-024 | Require resolution when blocking a sold seat | FR-024 | One sold entitlement creates one re-accommodation case before the block takes effect. |
| AC-025 | Generate departures only on selected operating days | FR-025; BR-SCH-01 | A Monday-only four-week window generates four departures. |
| AC-026 | Validate service date ranges | FR-026; BR-SCH-01 | An end date before the start date fails validation. |
| AC-027 | Override the base calendar on one service date | FR-027; BR-SCH-02 | Removing one of four Mondays leaves three departures. |
| AC-028 | Reject conflicting overrides for one calendar date | FR-028; BR-SCH-02 | A second contradictory override yields a conflict. |
| AC-029 | Publish only departures with a validated timetable and layout | FR-029 | A departure missing a vehicle produces zero public search results. |
| AC-030 | Prevent simultaneous vehicle assignments | FR-030 | Two overlapping departures cannot both use vehicle V17. |
| AC-031 | Preserve ordered instants across midnight | FR-031 | A 23:30 departure followed by a 01:15 arrival shows next-day arrival. |
| AC-032 | Reject a stop departure earlier than its arrival | FR-032 | An arrival at 09:20 with departure 09:18 blocks publication. |
| AC-033 | Passenger departure search | FR-033 | An overnight boarding at stop 2 appears when the passenger searches its local date; draft trips and reversed stop pairs produce zero matches. |
| AC-034 | Accessible availability view | FR-034 | A sold 04A is marked unavailable in both views for an overlapping journey; no response field contains its traveler's identity. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-035 | Select the effective segment and class fare on service date | FR-035; BR-FAR-01 | A future USD 14 fare leaves today's USD 12 quote unchanged. |
| AC-036 | Resolve equally specific competing rules before publication | FR-036; BR-FAR-01 | Two active identical-priority fares for the same journey fail validation. |
| AC-037 | Apply an eligible promotional discount once per qualifying passenger | FR-037; BR-FAR-02 | Two USD 12 fares with USD 1 off each total USD 22 before fees. |
| AC-038 | Enforce the redemption ceiling at commit | FR-038; BR-FAR-02 | Two requests for the final redemption produce one successful discount. |
| AC-039 | Apply a per-booking fee once irrespective of passenger count | FR-039 | Two discounted passengers plus one USD 2 fee yield USD 24. |
| AC-040 | Snapshot fee refundability on confirmation | FR-040 | A later policy update leaves the historical USD 2 fee unchanged. |
| AC-041 | Bind quote to itinerary, traveler mix, currency and expiry | FR-041 | Changing from two travelers to one requires a fresh quote. |
| AC-042 | Display all mandatory charges before payment | FR-042 | The customer sees USD 22 fare and USD 2 fee before authorizing USD 24. |
| AC-043 | Price and expiry disclosure | FR-043 | A two-traveler fixture shows USD 22 fare plus USD 2 fee and exactly USD 24 payable; an expired quote requires explicit acceptance of a replacement. |
| AC-044 | Allocate each seat-leg once across all sales channels | FR-044; BR-INV-01 | Web and counter requests racing for 04A on leg 2 produce one winner. |
| AC-045 | Allow seat reuse on adjacent nonoverlapping journeys | FR-045; BR-INV-01 | Bookings covering [1,2) and [2,3) can both use 04A. |
| AC-046 | Create a time-limited hold for all requested seats in one transaction | FR-046; BR-INV-02 | If one of two seats is unavailable neither seat is newly held. |
| AC-047 | Use authoritative server time for expiry | FR-047; BR-INV-02 | A ten-minute hold started at 09:00 is ineligible at exactly 09:10. |
| AC-048 | Expand each held seat range into consecutive legs | FR-048 | Holding one seat from occurrence 1 to 3 claims two leg rows. |
| AC-049 | Reject a hold containing overlapping duplicate selections | FR-049 | Submitting 04A twice for the same range produces zero allocations. |
| AC-050 | Append attributable allocation and release events | FR-050 | Releasing a two-leg hold leaves a dated release trace for each leg. |
| AC-051 | Release only inventory still owned by the expiring hold | FR-051 | A delayed expiry task cannot release a seat since acquired by another booking. |
| AC-052 | Verify contact ownership before exposing booking history | FR-052; BR-CUS-01 | An unverified account cannot list bookings by matching email alone. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-053 | Keep passenger accounts separate across operators | FR-053; BR-CUS-01 | An account for operator A cannot read operator B's booking by ID. |
| AC-054 | Support several named travelers booked by one contact | FR-054; BR-CUS-02 | One purchaser booking two seats creates two independently named travelers. |
| AC-055 | Preserve Khmer and Latin names on issue | FR-055; BR-CUS-02 | Both fixture names survive booking, ticket rendering and manifest export. |
| AC-056 | Capture a reachable service contact for guest bookings | FR-056 | A guest with a verified email can retrieve their own itinerary using a scoped challenge. |
| AC-057 | Mask contact details on shared counters | FR-057 | A list view shows only the last four phone digits. |
| AC-058 | Maintain separate promotional and service preferences | FR-058 | Disabling marketing excludes a passenger from the next promotional run. |
| AC-059 | Evaluate current consent at dispatch | FR-059 | A promotional notification queued before opt-out is suppressed. |
| AC-060 | Guest retrieval challenge | FR-060 | A valid grant for one booking cannot retrieve a second PNR or authorize an unrelated traveler change. |
| AC-061 | Confirm only a valid hold with an accepted settlement | FR-061; BR-BKG-01 | A provider success on a live matching hold confirms one PNR. |
| AC-062 | Do not disclose records on PNR alone | FR-062; BR-BKG-01 | A valid PNR with an incorrect retrieval challenge returns no itinerary. |
| AC-063 | Assign each traveler one entitlement for a specific trip segment | FR-063; BR-BKG-02 | Two travelers receive two independently cancellable items. |
| AC-064 | Retain item-level fare allocation on partial cancellation | FR-064; BR-BKG-02 | Cancelling the USD 11 item leaves the other USD 11 item active. |
| AC-065 | Use the same inventory checks for assisted sales | FR-065 | A counter cannot sell a leg currently held by an online passenger. |
| AC-066 | Record the cashier and open shift on cash sales | FR-066 | A cash sale attempted after shift close produces zero receipts. |
| AC-067 | Retain a chronological reservation history | FR-067 | A cancellation preserves the earlier confirmation event and its time. |
| AC-068 | Correlate retries with the original reservation action | FR-068 | Two identical confirms generate one confirmation event. |
| AC-069 | Bind each payment attempt to the expected amount and currency | FR-069; BR-PAY-01 | A USD 23 callback cannot settle a USD 24 reservation. |
| AC-070 | Reuse the initial result for identical payment retries | FR-070; BR-PAY-01 | Two identical create requests return one provider intent. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-071 | Authenticate and deduplicate provider notifications | FR-071; BR-PAY-02 | A duplicate verified success produces one settlement. |
| AC-072 | Quarantine unmatched provider events for reconciliation | FR-072; BR-PAY-02 | An unknown provider reference creates no booking or ticket. |
| AC-073 | Record captured funds even if the hold has expired | FR-073 | Late USD 24 capture creates a finance exception and issues zero tickets. |
| AC-074 | Reconcile currency using a stored exchange-rate snapshot | FR-074 | USD 24 at the example KHR 4000 per USD reconciles to KHR 96000. |
| AC-075 | Track unmatched or late captures to a documented outcome | FR-075 | A late capture remains in the exception queue until resolved. |
| AC-076 | Require independent evidence before marking a variance resolved | FR-076 | A case missing provider evidence cannot close. |
| AC-077 | Issue exactly one active ticket per confirmed entitlement | FR-077; BR-TKT-01 | Repeating an issuance message returns the same active ticket ID. |
| AC-078 | Preserve superseded revisions on exchange | FR-078; BR-TKT-01 | Validating revision 1 after exchange identifies it as superseded. |
| AC-079 | Use an opaque verifiable boarding credential without embedded passenger contact | FR-079; BR-TKT-02 | Decoding the fixture QR reveals neither phone number nor email. |
| AC-080 | Invalidate a replaced credential | FR-080; BR-TKT-02 | After reissue the old token fails a connected boarding check. |
| AC-081 | Produce printable and mobile tickets with local boarding details | FR-081 | Both versions show PNR, boarding stop, departure date, time and seat. |
| AC-082 | Regenerate a ticket from the issued snapshot | FR-082 | A later station rename leaves the historical PDF address unchanged. |
| AC-083 | Track ticket delivery separately from issuance | FR-083 | An email timeout leaves the ticket issued and accessible. |
| AC-084 | Retry delivery without creating another travel entitlement | FR-084 | Three resends produce one active ticket. |
| AC-085 | Portable boarding pass | FR-085 | After an email timeout the download returns the same active serial, boarding stop, seat and scheduled time and creates zero new entitlements. |
| AC-086 | Version cancellation terms and bind the applicable policy to sale | FR-086; BR-CHG-01 | A cancellation uses the terms accepted when the ticket was sold. |
| AC-087 | Evaluate cutoff at the boarding stop departure | FR-087; BR-CHG-01 | Two boardings on one through service can have different cutoff instants. |
| AC-088 | Cancel selected eligible items without voiding the group | FR-088; BR-CHG-02 | Cancelling one of two travelers leaves one active ticket. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-089 | Serialize cancellation against boarding | FR-089; BR-CHG-02 | A boarded ticket cannot complete a simultaneous voluntary cancellation. |
| AC-090 | Secure replacement inventory before relinquishing the original | FR-090 | If new seat acquisition fails the old ticket remains usable. |
| AC-091 | Collect approved positive fare differences before exchange commits | FR-091 | A USD 3 increase requires USD 3 additional settlement before reissue. |
| AC-092 | Compute refund from paid refundable components less penalty | FR-092 | A USD 11 fare less USD 2 penalty returns USD 9 with the booking fee retained. |
| AC-093 | Cap cumulative refunds against the captured amount | FR-093 | A second USD 9 refund for the same cancelled item is rejected. |
| AC-094 | Change preview and confirmation | FR-094 | Abandoning a USD 9 refund preview leaves both tickets active and creates zero refund transactions. |
| AC-095 | Generate a boarding list specific to trip and pickup stop | FR-095; BR-BRD-01 | Travelers boarding at stop 2 do not appear on stop 1's pickup list. |
| AC-096 | Stamp every manifest snapshot with its revision and generation time | FR-096; BR-BRD-01 | An amended manifest displays revision 2 and its cutoff timestamp. |
| AC-097 | Limit scanner access to its assigned trip and active shift | FR-097; BR-BRD-02 | A device assigned to trip T01 cannot board T02. |
| AC-098 | Revoke a lost device from connected access | FR-098; BR-BRD-02 | The next manifest refresh on a revoked device is denied. |
| AC-099 | Accept a current ticket once at its authorized boarding point | FR-099 | Two connected scanners reading one ticket record exactly one boarding. |
| AC-100 | Reject wrong-trip and wrong-stop scans explicitly | FR-100 | A T01 ticket presented for T02 returns WRONG_TRIP and no boarding. |
| AC-101 | Record manual boarding corrections with a supervisor reason | FR-101 | A correction preserves the initial scan and identifies its author. |
| AC-102 | Distinguish missed boarding from cancellation | FR-102 | A no-show after gate closure produces no automatic refund. |
| AC-103 | Station outage reconciliation | FR-103 | Two imported manual entries for the same ticket yield one boarded entitlement and one review exception; no device displays a live validation result while disconnected. |
| AC-104 | Record delays and cancellations against the affected trip | FR-104; BR-OPS-01 | One delay on T01 leaves T02's timing unchanged. |
| AC-105 | Show original and revised times together | FR-105; BR-OPS-01 | A departure delayed 30 minutes displays both times. |
| AC-106 | Revalidate seat and accessibility attributes on vehicle replacement | FR-106; BR-OPS-02 | A missing equivalent seat routes its traveler to manual review. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-107 | Pause affected sales during swap reconciliation | FR-107; BR-OPS-02 | No affected item confirms against a stale layout revision. |
| AC-108 | Offer verified alternatives to displaced travelers | FR-108 | A proposed replacement cannot confirm until its seats are secured. |
| AC-109 | Retain an auditable decline and eligible refund path | FR-109 | Declining an operator cancellation alternative keeps the refund request available. |
| AC-110 | Notify only affected active travelers once per disruption revision | FR-110 | Two versions of one notice create at most two sends per eligible recipient. |
| AC-111 | Publish Khmer and English notice versions independently | FR-111 | A bilingual notice exposes the approved text of each available locale. |
| AC-112 | Prevent overlapping open till shifts for one cashier and till | FR-112; BR-FIN-01 | A second simultaneous shift-open request returns a conflict. |
| AC-113 | Keep drawer totals separate by tender currency | FR-113; BR-FIN-01 | USD and KHR produce separate expected balances. |
| AC-114 | Record immutable receipts and authorized cash payouts | FR-114; BR-FIN-02 | A USD 24 cash sale adds USD 24 to expected drawer cash. |
| AC-115 | Correct erroneous cash entries through linked reversals | FR-115; BR-FIN-02 | Reversing a USD 4 adjustment creates an opposite USD 4 entry. |
| AC-116 | Calculate variance from counted cash less expected cash | FR-116 | USD 20 float plus USD 24 sales less USD 9 refunds gives USD 35 expected; USD 34 counted gives minus USD 1. |
| AC-117 | Require supervisor disposition of nonzero variances | FR-117 | A minus USD 1 variance stays flagged until reviewed. |
| AC-118 | Export balanced postings per event and currency | FR-118 | A USD 24 settlement debits cash and credits the configured liabilities by USD 24 in total. |
| AC-119 | Reuse event references on export replay | FR-119 | Running an unchanged export twice introduces zero new journal event IDs. |
| AC-120 | Record operator, actor, reason and time for privileged overrides | FR-120; BR-AUD-01 | A forced seat reassignment creates a trace to both old and new seats. |
| AC-121 | Exclude payment secrets from audit details | FR-121; BR-AUD-01 | A test export contains zero card numbers or authentication tokens. |
| AC-122 | Apply the requester's operator and station scope to every report | FR-122; BR-AUD-02 | A station-only report contains no other station's counter sales. |
| AC-123 | Reproduce report totals at a recorded cutoff | FR-123; BR-AUD-02 | A later refund appears only when a new cutoff is used. |
| AC-124 | Queue booking confirmations and notices independently of checkout success | FR-124 | An unavailable messaging provider leaves a paid booking confirmed. |

22.1 Functional Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-125 | Suppress repeated dispatch of the same occurrence | FR-125 | A worker restart creates no second send for an acknowledged message. |
| AC-126 | Stage and validate timetable and fleet imports before publication | FR-126 | One invalid stop reference blocks publication of the affected batch. |
| AC-127 | Use stable source identifiers on replay | FR-127 | Replaying a 100-row accepted route file adds zero duplicate routes. |
| AC-128 | Leg load calculation | FR-128 | Two through travelers on two seats across two legs yield four occupied seat-legs, two travelers and 100 percent load; zero capacity displays unavailable. |

### 22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-NFR-01 | Performance: Concurrent users | NFR-01 | At 500 concurrent search users and 50 checkout sessions over 30 minutes, at least 99% of valid requests complete without server errors. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-02 | Performance: Large dataset handling | NFR-02 | Seed 10,000 departures, 1 million bookings and 10 million seat-leg rows. Indexed PNR lookup completes within 1 second at p95. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-03 | Performance: Search latency | NFR-03 | For the reference load, origin/destination/date searches return the first 20 results within 2 seconds at p95. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-04 | Performance: Seat selection | NFR-04 | A two-traveler, four-leg hold commits within 1.5 seconds at p95, excluding client network time. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-05 | Performance: Boarding throughput | NFR-05 | Two online scanners can process 60 distinct tickets per minute with p95 API response under 1 second. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-06 | Performance: Manifest generation | NFR-06 | A 60-seat manifest renders within 3 seconds at p95 on the reference dataset. Verified by: Load test (k6/Locust) on the reference dataset; results recorded per endpoint. |
| AC-NFR-07 | Availability: Sales service | NFR-07 | Proposed monthly availability is 99.9% for search and the inventory transaction API during the pilot. Verified by: Monitoring report over a 30-day pilot. |
| AC-NFR-08 | Availability: Messaging isolation | NFR-08 | A 30-minute messaging outage does not prevent confirmation, counter receipts or ticket retrieval. Verified by: Monitoring report over a 30-day pilot. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-NFR-09 | Reliability: No oversell | NFR-09 | In 100 concurrent requests for the same seat and overlapping segment, at most one active claim commits. Verified by: Fault-injection and restore tests. |
| AC-NFR-10 | Reliability: Group atomicity | NFR-10 | Across 50 failures during multi-seat allocation, every request commits all requested legs or zero legs. Verified by: Fault-injection and restore tests. |
| AC-NFR-11 | Reliability: Late capture | NFR-11 | In 50 expired-hold fixtures, exactly zero late captures displace a newer claim. Verified by: Fault-injection and restore tests. |
| AC-NFR-12 | Reliability: Callback replay | NFR-12 | 100 identical verified success callbacks create one captured settlement and one issuance event. Verified by: Fault-injection and restore tests. |
| AC-NFR-13 | Reliability: Uncertain payment | NFR-13 | A provider timeout leaves the reservation pending or expired with a reconcilable payment reference. Verified by: Fault-injection and restore tests. |
| AC-NFR-14 | Reliability: Cash commit | NFR-14 | A failure between recording tender and confirming inventory leaves zero partial counter sales. Verified by: Fault-injection and restore tests. |
| AC-NFR-15 | Reliability: Scanner replay | NFR-15 | In 100 simultaneous duplicate online scans exactly one board is accepted for an eligible ticket. Verified by: Fault-injection and restore tests. |
| AC-NFR-16 | Scalability: Peak schedules | NFR-16 | Publishing 1,000 departures in a batch completes within 10 minutes while keeping search p95 under 3 seconds. Verified by: Scale-out test adding API replicas. |
| AC-NFR-17 | Scalability: Large reports | NFR-17 | A 100,000-row sales report acknowledges a queued job within 2 seconds and completes within 10 minutes on the reference deployment. Verified by: Scale-out test adding API replicas. |
| AC-NFR-18 | Usability: Passenger purchase | NFR-18 | At least four of five first-time pilot passengers complete a two-seat mobile purchase within 4 minutes using the fixture provider. Verified by: UAT timed tasks with 5 trained users. |
| AC-NFR-19 | Usability: Assisted sale | NFR-19 | Four of five trained agents sell and print one cash ticket within 90 seconds. Verified by: UAT timed tasks with 5 trained users. |
| AC-NFR-20 | Usability: Boarding identity | NFR-20 | All pilot crew distinguish wrong-trip, already-boarded and accepted scans in ten fixture scans each. Verified by: UAT timed tasks with 5 trained users. |
| AC-NFR-21 | Accessibility: Seat map parity | NFR-21 | Keyboard and screen-reader users can select every sellable seat through an equivalent labeled seat list. Verified by: axe automated scan and manual keyboard review. |
| AC-NFR-22 | Accessibility: State labels | NFR-22 | Free, held, blocked and sold seat states have text equivalents in both locales. Verified by: axe automated scan and manual keyboard review. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-NFR-23 | Accessibility: Countdown | NFR-23 | Show absolute expiry and remaining time without announcing every second to assistive technology. Verified by: axe automated scan and manual keyboard review. |
| AC-NFR-24 | Accessibility: Zoom | NFR-24 | At 200% browser zoom, all payment and cancellation confirmation controls remain reachable. Verified by: axe automated scan and manual keyboard review. |
| AC-NFR-25 | Compatibility: Browser matrix | NFR-25 | Run search, purchase and retrieval in current supported desktop Chrome and Edge plus mobile Safari and Chrome before release. Verified by: Cross-browser and device test matrix. |
| AC-NFR-26 | Compatibility: Printers | NFR-26 | Ticket serial, QR and boarding station remain readable on the pilot A4 and thermal printer templates. Verified by: Cross-browser and device test matrix. |
| AC-NFR-27 | Localization: Khmer text | NFR-27 | A native reviewer verifies 20 passenger and station names and both ticket templates before rollout. Verified by: Visual regression with Khmer sample set; native review. |
| AC-NFR-28 | Localization: Overnight trips | NFR-28 | All midnight-crossing fixtures show the correct local arrival date and origin service date. Verified by: Visual regression with Khmer sample set; native review. |
| AC-NFR-29 | Localization: Currency | NFR-29 | All dual-currency receipts show amount, currency and rate snapshot independently of later rate changes. Verified by: Visual regression with Khmer sample set; native review. |
| AC-NFR-30 | Data: Exact amounts | NFR-30 | All 100 fare and refund fixtures reconcile to the configured currency minor unit using decimal arithmetic. Verified by: Schema CI check and unit tests. |
| AC-NFR-31 | Data: Stop identity | NFR-31 | Every sold entitlement resolves to two ordered stop occurrences on the same trip revision. Verified by: Schema CI check and unit tests. |
| AC-NFR-32 | Data: Inventory equation | NFR-32 | For each published sellable leg, free plus held plus sold plus blocked equals physical capacity at a consistent snapshot. Verified by: Schema CI check and unit tests. |
| AC-NFR-33 | Auditability: Event lineage | NFR-33 | Trace 30 sampled refunds back to the original settlement, cancellation or late-capture case, requester and approval. Verified by: Audit coverage test per event type. |
| AC-NFR-34 | Privacy: Minimal manifest | NFR-34 | The crew manifest contains no payment credentials and no contact details beyond the approved operational fields. Verified by: Access review and log inspection. |
| AC-NFR-35 | Operability: Hold expiry backlog | NFR-35 | Alert within 5 minutes when expiry processing falls more than 2 minutes behind; authoritative sale checks still reject expired holds. Verified by: Dashboard and alert test. |
| AC-NFR-36 | Operability: Provider queue | NFR-36 | Alert on unmatched captures older than the configured 15-minute pilot threshold. Verified by: Dashboard and alert test. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-NFR-37 | Backup: Recovery point | NFR-37 | Demonstrate recovery to within 15 minutes of an agreed outage timestamp in the pilot restore drill. Verified by: Monthly restore test record. |
| AC-NFR-38 | Backup: Recovery time | NFR-38 | Restore operator data and ticket artifacts within 4 hours on a compatible isolated host. Verified by: Monthly restore test record. |
| AC-NFR-39 | Deployment: Release rehearsal | NFR-39 | Complete one upgrade and rollback rehearsal against a production-sized synthetic snapshot before pilot. Verified by: Image scan and deployment rehearsal. |
| AC-NFR-40 | Portability: On-premises installation | NFR-40 | Install the pinned service set on a clean supported host and complete a cash sale and a connected boarding scan. Verified by: On-premises install rehearsal. |
| AC-NFR-41 | Maintainability: Contract evolution | NFR-41 | Apply API compatibility checks to search, hold, pay, refund and scan endpoints before releasing a new client. Verified by: CI quality gates and code review checklist. |
| AC-NFR-42 | Maintainability: Schema migrations | NFR-42 | Every release includes a tested forward migration and a documented restore point for incompatible schema changes. Verified by: CI quality gates and code review checklist. |
| AC-NFR-43 | Supportability: Correlation | NFR-43 | Resolve a passenger-reported PNR to its payment and issuance correlation IDs within 5 minutes without viewing provider secrets. Verified by: Error trace exercise. |
| AC-NFR-44 | Privacy: Retention | NFR-44 | Apply each approved retention rule to its configured record class; preserve every active legal or finance hold in the disposal drill. Verified by: Access review and log inspection. |
| AC-NFR-45 | Operability: Dashboard freshness | NFR-45 | Display report cutoff and processing lag; flag operational snapshots more than 5 minutes behind. Verified by: Dashboard and alert test. |
| AC-SEC-01 | Authorization: Tenant boundary | SEC-01 | Derive operator from the verified context and enforce PostgreSQL row-level policies on tenant-owned data. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-02 | Authorization: Station scope | SEC-02 | Restrict cash drawers, counter sales and close reports to assigned stations and duties. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-03 | Authorization: Trip scope | SEC-03 | A boarding principal can retrieve only the manifest for its assigned trip and effective shift. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-04 | Authorization: Passenger ownership | SEC-04 | Require current account ownership or scoped guest proof before retrieval, cancellation, exchange or ticket download. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-SEC-05 | Authorization: Finance separation | SEC-05 | Reject approval by the person who requested a restricted refund or initiated a variance override. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-06 | Authorization: Command permissions | SEC-06 | Restrict provider ingestion, ticket issuance, hold expiry and export writes to specifically authorized service identities. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-07 | Authentication: Staff MFA | SEC-07 | Require a second factor for operator administration, finance approval and supervisor override. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-08 | Authentication: Guest challenge | SEC-08 | Bind a short-lived, rate-limited retrieval challenge to booking, contact and intended action. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-09 | Authentication: Credential rotation | SEC-09 | Revoke refresh-token families on replay and expire sessions after configured inactivity. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-10 | Authentication: Session revocation | SEC-10 | Invalidate staff and scanner access when assignments expire or devices are disabled. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-11 | Payment: Hosted tender | SEC-11 | Collect card or wallet credentials only through a selected provider's hosted interface. Store merchant references and settlement evidence. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-12 | Payment: Callback identity | SEC-12 | Authenticate provider notifications, check expected merchant and currency, and persist their external event IDs uniquely. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-13 | Payment: Replay mismatch | SEC-13 | Reject an operation key reused with a different amount, currency, booking or payload digest. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-14 | Payment: Refund authorization | SEC-14 | Request a provider refund only against an approved source capture with sufficient remaining refundable balance. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-15 | Privacy: Public search | SEC-15 | Return published availability without traveler identities, booking owners or payment details. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-16 | Privacy: Counter masking | SEC-16 | Mask contact details outside the authorized retrieval workflow. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-SEC-17 | Privacy: Ticket token | SEC-17 | Exclude contact details and payment references from the boarding credential payload. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-18 | Privacy: Notification contents | SEC-18 | Send a scoped retrieval link or limited itinerary details appropriate to the approved purpose. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-19 | Storage: Private artifacts | SEC-19 | Keep ticket PDFs, cash reports and manifests private; issue short-lived URLs only after authorization. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-20 | Storage: Retention holds | SEC-20 | A hold must prevent destruction of disputed payment and boarding evidence until authorized release. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-21 | Integrity: Current revision | SEC-21 | Verify current ticket revision, seat, trip and boarding occurrence before accepting a scan. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-22 | Integrity: Atomic claims | SEC-22 | Enforce database uniqueness per trip, layout seat and leg and validate ownership at release. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-23 | Integrity: Audit trail | SEC-23 | Append events for seat overrides, cash corrections, refunds and access grants with actor and reason. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-24 | Integrity: Input validation | SEC-24 | Validate counts, bounds, stop order and currency against server-side reference data on every mutation. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-25 | Operations: Transport | SEC-25 | Use authenticated encrypted transport for public clients and provider callbacks. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-26 | Operations: Key handling | SEC-26 | Store ticket verification and provider keys in the deployment secret store; rehearse rotation before launch. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-27 | Operations: Rate limits | SEC-27 | Apply operator-aware limits to public searches, guest challenges and credential checks without exposing booking existence. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-28 | Operations: Log hygiene | SEC-28 | Keep passwords, full QR tokens, payment secrets and one-time codes out of logs and analytics. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |

22.2 Non-Functional and Security Acceptance Criteria

| AC ID | Capability | Traces To | Measurable Acceptance Criterion |
| --- | --- | --- | --- |
| AC-SEC-29 | Operations: Import intake | SEC-29 | Validate file type, size, row limits and business references in quarantine before committing a schedule import. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |
| AC-SEC-30 | Operations: Recovery isolation | SEC-30 | Restrict backup restoration to authorized operators and keep restored passenger records isolated. Verified by: ASVS 5.0 L2 checklist item review, automated security tests and penetration test report. |

# 23. Test Scenarios (Given-When-Then)

Use independent sessions for web and counter races. Inject time using a controlled test clock. Verify both sides of a transaction after retries, timeouts and expiry.

In addition to the scenarios below, every acceptance criterion in Section 22 is executed as an acceptance test case with ID AT-NNN equal to its AC number (e.g. AT-045 verifies AC-045 and FR-045); the traceability matrix lists both.

### 23.1 Operator identity and access

TS-001 — Isolate operators by session tenant (Positive; traces: FR-001; no rule)

GIVEN operator PP01 has a configured operator identity and access fixture,

WHEN the operator administrator exercises the operators control,

THEN Given two operators with route PP01, each sees only its own route.

TS-002 — Revoke access when a staff account is disabled (Negative; traces: FR-003; no rule)

GIVEN operator PP01 has a configured operator identity and access fixture,

WHEN the operator administrator exercises the staff control,

THEN The next protected request from the disabled account is denied.

TS-003 — Restrict counter activity to assigned stations (Negative; traces: FR-005; no rule)

GIVEN operator PP01 has a configured operator identity and access fixture,

WHEN the operator administrator exercises the assignments control,

THEN A PP counter agent cannot settle a BTB till.

TS-004 — Bind one signed-in principal to each session (Negative; traces: FR-007; no rule)

GIVEN operator PP01 has a configured operator identity and access fixture,

WHEN the operator administrator exercises the sessions control,

THEN A session claiming both a passenger and a staff principal is rejected.

### 23.2 Stations and route patterns

TS-005 — Publish boarding address and local time zone per station (Positive; traces: FR-009; no rule)

GIVEN operator PP01 has a configured stations and route patterns fixture,

WHEN the service planner exercises the stations control,

THEN Two city terminals display different station codes and boarding addresses.

TS-006 — Version a route before changing its stopping pattern (Positive; traces: FR-011; no rule)

GIVEN operator PP01 has a configured stations and route patterns fixture,

WHEN the service planner exercises the routes control,

THEN An already published trip still references revision 1 after revision 2 is created.

TS-007 — Distinguish repeated visits to the same station by stop occurrence (Positive; traces: FR-013; no rule)

GIVEN operator PP01 has a configured stations and route patterns fixture,

WHEN the service planner exercises the stop calls control,

THEN A loop visiting PP twice has two different occurrence IDs.

TS-008 — Store distance for each consecutive route leg (Positive; traces: FR-015; no rule)

GIVEN operator PP01 has a configured stations and route patterns fixture,

WHEN the service planner exercises the distances control,

THEN Three ordered calls produce exactly two leg distances.

### 23.3 Fleet and seat layouts

TS-009 — Version seating layouts used by published departures (Positive; traces: FR-017; no rule)

GIVEN operator PP01 has a configured fleet and seat layouts fixture,

WHEN the service planner exercises the layouts control,

THEN Changing row 4 creates a new revision while issued tickets retain their seat IDs.

TS-010 — Identify sellable seats separately from aisles and driver space (Positive; traces: FR-019; no rule)

GIVEN operator PP01 has a configured fleet and seat layouts fixture,

WHEN the service planner exercises the seats control,

THEN A 40-seat layout exposes exactly 40 selectable seats and no aisle cells.

TS-011 — Validate vehicle capacity against its assigned layout (Negative; traces: FR-021; no rule)

GIVEN operator PP01 has a configured fleet and seat layouts fixture,

WHEN the service planner exercises the vehicles control,

THEN A 38-place vehicle cannot publish a 40-place sellable layout.

TS-012 — Block a specific seat over a stated leg range (Positive; traces: FR-023; no rule)

GIVEN operator PP01 has a configured fleet and seat layouts fixture,

WHEN the service planner exercises the restrictions control,

THEN Blocking 04A on legs 1 and 2 leaves leg 3 sellable.

### 23.4 Timetables and departures

TS-013 — Generate departures only on selected operating days (Positive; traces: FR-025; no rule)

GIVEN operator PP01 has a configured timetables and departures fixture,

WHEN the service planner exercises the calendars control,

THEN A Monday-only four-week window generates four departures.

TS-014 — Override the base calendar on one service date (Positive; traces: FR-027; no rule)

GIVEN operator PP01 has a configured timetables and departures fixture,

WHEN the service planner exercises the exceptions control,

THEN Removing one of four Mondays leaves three departures.

TS-015 — Publish only departures with a validated timetable and layout (Negative; traces: FR-029; no rule)

GIVEN operator PP01 has a configured timetables and departures fixture,

WHEN the service planner exercises the trips control,

THEN A departure missing a vehicle produces zero public search results.

TS-016 — Preserve ordered instants across midnight (Positive; traces: FR-031; no rule)

GIVEN operator PP01 has a configured timetables and departures fixture,

WHEN the service planner exercises the trip calls control,

THEN A 23:30 departure followed by a 01:15 arrival shows next-day arrival.

### 23.5 Fares and quotations

TS-017 — Select the effective segment and class fare on service date (Positive; traces: FR-035; no rule)

GIVEN operator PP01 has a configured fares and quotations fixture,

WHEN the pricing manager exercises the fare rules control,

THEN A future USD 14 fare leaves today's USD 12 quote unchanged.

TS-018 — Apply an eligible promotional discount once per qualifying passenger (Positive; traces: FR-037; no rule)

GIVEN operator PP01 has a configured fares and quotations fixture,

WHEN the pricing manager exercises the promotions control,

THEN Two USD 12 fares with USD 1 off each total USD 22 before fees.

TS-019 — Apply a per-booking fee once irrespective of passenger count (Positive; traces: FR-039; no rule)

GIVEN operator PP01 has a configured fares and quotations fixture,

WHEN the pricing manager exercises the fee rules control,

THEN Two discounted passengers plus one USD 2 fee yield USD 24.

TS-020 — Bind quote to itinerary, traveler mix, currency and expiry (Positive; traces: FR-041, FR-043; no rule)

GIVEN operator PP01 has a configured fares and quotations fixture,

WHEN the pricing manager exercises the quotes control,

THEN Changing from two travelers to one requires a fresh quote.

### 23.6 Availability and seat holds

TS-021 — Allocate each seat-leg once across all sales channels (Concurrency; traces: FR-044, FR-045; no rule)

GIVEN operator PP01 has a configured availability and seat holds fixture,

WHEN the dispatcher exercises the leg inventory control,

THEN Web and counter requests racing for 04A on leg 2 produce one winner.

TS-022 — Create a time-limited hold for all requested seats in one transaction (Positive; traces: FR-046; no rule)

GIVEN operator PP01 has a configured availability and seat holds fixture,

WHEN the dispatcher exercises the holds control,

THEN If one of two seats is unavailable neither seat is newly held.

TS-023 — Expand each held seat range into consecutive legs (Positive; traces: FR-048, FR-049; no rule)

GIVEN operator PP01 has a configured availability and seat holds fixture,

WHEN the dispatcher exercises the hold items control,

THEN Holding one seat from occurrence 1 to 3 claims two leg rows.

TS-024 — Append attributable allocation and release events (Positive; traces: FR-050, FR-051; no rule)

GIVEN operator PP01 has a configured availability and seat holds fixture,

WHEN the dispatcher exercises the inventory events control,

THEN Releasing a two-leg hold leaves a dated release trace for each leg.

### 23.7 Passenger identity and contact

TS-025 — Verify contact ownership before exposing booking history (Negative; traces: FR-052; no rule)

GIVEN operator PP01 has a configured passenger identity and contact fixture,

WHEN the customer support exercises the accounts control,

THEN An unverified account cannot list bookings by matching email alone.

TS-026 — Support several named travelers booked by one contact (Positive; traces: FR-054; no rule)

GIVEN operator PP01 has a configured passenger identity and contact fixture,

WHEN the customer support exercises the travelers control,

THEN One purchaser booking two seats creates two independently named travelers.

TS-027 — Capture a reachable service contact for guest bookings (Positive; traces: FR-056; no rule)

GIVEN operator PP01 has a configured passenger identity and contact fixture,

WHEN the customer support exercises the contacts control,

THEN A guest with a verified email can retrieve their own itinerary using a scoped challenge.

TS-028 — Maintain separate promotional and service preferences (Positive; traces: FR-058; no rule)

GIVEN operator PP01 has a configured passenger identity and contact fixture,

WHEN the customer support exercises the preferences control,

THEN Disabling marketing excludes a passenger from the next promotional run.

### 23.8 Reservations and sales channels

TS-029 — Confirm only a valid hold with an accepted settlement (Positive; traces: FR-061; no rule)

GIVEN operator PP01 has a configured reservations and sales channels fixture,

WHEN the counter agent exercises the bookings control,

THEN A provider success on a live matching hold confirms one PNR.

TS-030 — Assign each traveler one entitlement for a specific trip segment (Positive; traces: FR-063, FR-064; no rule)

GIVEN operator PP01 has a configured reservations and sales channels fixture,

WHEN the counter agent exercises the booking items control,

THEN Two travelers receive two independently cancellable items.

TS-031 — Use the same inventory checks for assisted sales (Negative; traces: FR-065; no rule)

GIVEN operator PP01 has a configured reservations and sales channels fixture,

WHEN the counter agent exercises the counter sales control,

THEN A counter cannot sell a leg currently held by an online passenger.

TS-032 — Retain a chronological reservation history (Positive; traces: FR-067, FR-068; no rule)

GIVEN operator PP01 has a configured reservations and sales channels fixture,

WHEN the counter agent exercises the booking events control,

THEN A cancellation preserves the earlier confirmation event and its time.

### 23.9 Payments and reconciliation

TS-033 — Bind each payment attempt to the expected amount and currency (Negative; traces: FR-069; no rule)

GIVEN operator PP01 has a configured payments and reconciliation fixture,

WHEN the finance officer exercises the payment intents control,

THEN A USD 23 callback cannot settle a USD 24 reservation.

TS-034 — Authenticate and deduplicate provider notifications (Positive; traces: FR-071; no rule)

GIVEN operator PP01 has a configured payments and reconciliation fixture,

WHEN the finance officer exercises the provider events control,

THEN A duplicate verified success produces one settlement.

TS-035 — Record captured funds even if the hold has expired (Negative; traces: FR-073; no rule)

GIVEN operator PP01 has a configured payments and reconciliation fixture,

WHEN the finance officer exercises the settlements control,

THEN Late USD 24 capture creates a finance exception and issues zero tickets.

TS-036 — Track unmatched or late captures to a documented outcome (Positive; traces: FR-075; no rule)

GIVEN operator PP01 has a configured payments and reconciliation fixture,

WHEN the finance officer exercises the reconciliation cases control,

THEN A late capture remains in the exception queue until resolved.

### 23.10 Ticket issue and verification

TS-037 — Issue exactly one active ticket per confirmed entitlement (Positive; traces: FR-077; no rule)

GIVEN operator PP01 has a configured ticket issue and verification fixture,

WHEN the counter agent exercises the tickets control,

THEN Repeating an issuance message returns the same active ticket ID.

TS-038 — Use an opaque verifiable boarding credential without embedded passenger contact (Positive; traces: FR-079; no rule)

GIVEN operator PP01 has a configured ticket issue and verification fixture,

WHEN the counter agent exercises the ticket tokens control,

THEN Decoding the fixture QR reveals neither phone number nor email.

TS-039 — Produce printable and mobile tickets with local boarding details (Positive; traces: FR-081, FR-085; no rule)

GIVEN operator PP01 has a configured ticket issue and verification fixture,

WHEN the counter agent exercises the artifacts control,

THEN Both versions show PNR, boarding stop, departure date, time and seat.

TS-040 — Track ticket delivery separately from issuance (Positive; traces: FR-083, FR-085; no rule)

GIVEN operator PP01 has a configured ticket issue and verification fixture,

WHEN the counter agent exercises the delivery attempts control,

THEN An email timeout leaves the ticket issued and accessible.

### 23.11 Cancellation and exchange

TS-041 — Version cancellation terms and bind the applicable policy to sale (Positive; traces: FR-086; no rule)

GIVEN operator PP01 has a configured cancellation and exchange fixture,

WHEN the customer support exercises the policies control,

THEN A cancellation uses the terms accepted when the ticket was sold.

TS-042 — Cancel selected eligible items without voiding the group (Positive; traces: FR-088; no rule)

GIVEN operator PP01 has a configured cancellation and exchange fixture,

WHEN the customer support exercises the cancellations control,

THEN Cancelling one of two travelers leaves one active ticket.

TS-043 — Secure replacement inventory before relinquishing the original (Negative; traces: FR-090; no rule)

GIVEN operator PP01 has a configured cancellation and exchange fixture,

WHEN the customer support exercises the exchanges control,

THEN If new seat acquisition fails the old ticket remains usable.

TS-044 — Compute refund from paid refundable components less penalty (Positive; traces: FR-092; no rule)

GIVEN operator PP01 has a configured cancellation and exchange fixture,

WHEN the customer support exercises the refunds control,

THEN A USD 11 fare less USD 2 penalty returns USD 9 with the booking fee retained.

### 23.12 Boarding and manifests

TS-045 — Generate a boarding list specific to trip and pickup stop (Positive; traces: FR-095, FR-103; no rule)

GIVEN operator PP01 has a configured boarding and manifests fixture,

WHEN the boarding crew exercises the manifests control,

THEN Travelers boarding at stop 2 do not appear on stop 1's pickup list.

TS-046 — Limit scanner access to its assigned trip and active shift (Negative; traces: FR-097; no rule)

GIVEN operator PP01 has a configured boarding and manifests fixture,

WHEN the boarding crew exercises the device assignments control,

THEN A device assigned to trip T01 cannot board T02.

TS-047 — Accept a current ticket once at its authorized boarding point (Positive; traces: FR-099; no rule)

GIVEN operator PP01 has a configured boarding and manifests fixture,

WHEN the boarding crew exercises the scans control,

THEN Two connected scanners reading one ticket record exactly one boarding.

TS-048 — Record manual boarding corrections with a supervisor reason (Positive; traces: FR-101, FR-103; no rule)

GIVEN operator PP01 has a configured boarding and manifests fixture,

WHEN the boarding crew exercises the boarding events control,

THEN A correction preserves the initial scan and identifies its author.

### 23.13 Disruptions and vehicle changes

TS-049 — Record delays and cancellations against the affected trip (Positive; traces: FR-104; no rule)

GIVEN operator PP01 has a configured disruptions and vehicle changes fixture,

WHEN the dispatcher exercises the incidents control,

THEN One delay on T01 leaves T02's timing unchanged.

TS-050 — Revalidate seat and accessibility attributes on vehicle replacement (Positive; traces: FR-106; no rule)

GIVEN operator PP01 has a configured disruptions and vehicle changes fixture,

WHEN the dispatcher exercises the swaps control,

THEN A missing equivalent seat routes its traveler to manual review.

TS-051 — Offer verified alternatives to displaced travelers (Negative; traces: FR-108; no rule)

GIVEN operator PP01 has a configured disruptions and vehicle changes fixture,

WHEN the dispatcher exercises the reaccommodations control,

THEN A proposed replacement cannot confirm until its seats are secured.

TS-052 — Notify only affected active travelers once per disruption revision (Positive; traces: FR-110; no rule)

GIVEN operator PP01 has a configured disruptions and vehicle changes fixture,

WHEN the dispatcher exercises the notices control,

THEN Two versions of one notice create at most two sends per eligible recipient.

### 23.14 Cash shifts and accounting export

TS-053 — Prevent overlapping open till shifts for one cashier and till (Concurrency; traces: FR-112; no rule)

GIVEN operator PP01 has a configured cash shifts and accounting export fixture,

WHEN the finance officer exercises the shifts control,

THEN A second simultaneous shift-open request returns a conflict.

TS-054 — Record immutable receipts and authorized cash payouts (Positive; traces: FR-114; no rule)

GIVEN operator PP01 has a configured cash shifts and accounting export fixture,

WHEN the finance officer exercises the cash movements control,

THEN A USD 24 cash sale adds USD 24 to expected drawer cash.

TS-055 — Calculate variance from counted cash less expected cash (Positive; traces: FR-116; no rule)

GIVEN operator PP01 has a configured cash shifts and accounting export fixture,

WHEN the finance officer exercises the closings control,

THEN USD 20 float plus USD 24 sales less USD 9 refunds gives USD 35 expected; USD 34 counted gives minus USD 1.

TS-056 — Export balanced postings per event and currency (Positive; traces: FR-118; no rule)

GIVEN operator PP01 has a configured cash shifts and accounting export fixture,

WHEN the finance officer exercises the journal exports control,

THEN A USD 24 settlement debits cash and credits the configured liabilities by USD 24 in total.

### 23.15 Audit, reporting and service messages

TS-057 — Record operator, actor, reason and time for privileged overrides (Positive; traces: FR-120, FR-121; no rule)

GIVEN operator PP01 has a configured audit, reporting and service messages fixture,

WHEN the operations auditor exercises the audit events control,

THEN A forced seat reassignment creates a trace to both old and new seats.

TS-058 — Apply the requester's operator and station scope to every report (Positive; traces: FR-122, FR-128; no rule)

GIVEN operator PP01 has a configured audit, reporting and service messages fixture,

WHEN the operations auditor exercises the report runs control,

THEN A station-only report contains no other station's counter sales.

TS-059 — Queue booking confirmations and notices independently of checkout success (Positive; traces: FR-124; no rule)

GIVEN operator PP01 has a configured audit, reporting and service messages fixture,

WHEN the operations auditor exercises the messages control,

THEN An unavailable messaging provider leaves a paid booking confirmed.

TS-060 — Stage and validate timetable and fleet imports before publication (Negative; traces: FR-126; no rule)

GIVEN operator PP01 has a configured audit, reporting and service messages fixture,

WHEN the operations auditor exercises the imports control,

THEN One invalid stop reference blocks publication of the affected batch.

### 23.16 Cross-channel acceptance

TS-061 — Adjacent journeys reuse one seat (Concurrency; traces: FR-044, FR-045, FR-046; no rule)

GIVEN seat 04A is confirmed for PP to BTB,

WHEN a traveler requests 04A from BTB to SR,

THEN the request commits because the two half-open ranges share zero legs.

TS-062 — Through passenger conflicts with a short segment (Negative; traces: FR-044, FR-045, FR-046; no rule)

GIVEN 04A is sold on BTB to SR,

WHEN a traveler requests 04A from PP to SR,

THEN the whole request fails and the PP to BTB leg remains available.

TS-063 — Atomic group selection (Concurrency; traces: FR-046, FR-048, FR-049; no rule)

GIVEN 04B has just been taken by the counter,

WHEN a web passenger requests 04A and 04B,

THEN neither new claim commits.

TS-064 — Expiry boundary (Edge; traces: FR-046, FR-073; no rule)

GIVEN a hold expires at 09:10:00,

WHEN the authoritative confirmation decision occurs at exactly 09:10:00,

THEN no ticket issues and a verified capture becomes a reconciliation case.

TS-065 — Stale expiry worker (Concurrency; traces: FR-046, FR-050, FR-051; no rule)

GIVEN a newer booking owns a previously expired seat-leg,

WHEN an old release job runs,

THEN ownership mismatch prevents releasing the newer allocation.

TS-066 — Out-of-order provider callbacks (Edge; traces: FR-071, FR-073; no rule)

GIVEN a matched successful capture has been recorded,

WHEN an older pending notification arrives,

THEN the sale remains confirmed and the capture is retained exactly once.

TS-067 — Collection replay (Concurrency; traces: FR-069, FR-071; no rule)

GIVEN two callbacks report the same captured merchant transaction,

WHEN both workers process concurrently,

THEN one settlement and one ticket-issuance event are committed.

TS-068 — Untrusted redirect (Negative; traces: FR-061, FR-069; no rule)

GIVEN a browser returns from hosted checkout without a verified capture,

WHEN the client refreshes the receipt screen,

THEN payment remains pending and there is no active QR.

TS-069 — Two-traveler quote (Calculation; traces: FR-039, FR-041, FR-043; no rule)

GIVEN two USD 12 fares qualify for USD 1 discount each,

WHEN the quote adds one USD 2 booking fee,

THEN the authorized total is USD 24.

TS-070 — Partial refund (Calculation; traces: FR-088, FR-092; no rule)

GIVEN a USD 24 booking has two USD 11 refundable items plus one nonrefundable USD 2 fee,

WHEN one eligible item is cancelled with a USD 2 penalty,

THEN USD 9 is refundable and one ticket stays active.

TS-071 — Refund and scan race (Concurrency; traces: FR-088, FR-099; no rule)

GIVEN an eligible unboarded ticket exists,

WHEN cancel and scan compete on the same entitlement,

THEN at most one transition wins and finance follows the committed state.

TS-072 — Duplicate scan (Concurrency; traces: FR-077, FR-099; no rule)

GIVEN two connected devices are assigned to T01,

WHEN both scan the same valid ticket at PP,

THEN one traveler boards and the second device receives a duplicate result.

TS-073 — Downstream midnight pickup (Edge; traces: FR-031, FR-095, FR-103; no rule)

GIVEN the origin departs before midnight and pickup two occurs after midnight,

WHEN crew retrieves the pickup-two list,

THEN the manifest displays the following local date and original trip service date.

TS-074 — Vehicle capacity loss (Edge; traces: FR-106, FR-108; no rule)

GIVEN a replacement vehicle lacks an equivalent seat for one active traveler,

WHEN dispatch stages the swap,

THEN one unresolved case remains and no silent downgrade occurs.

TS-075 — Passenger isolation (Negative; traces: FR-061, FR-081, FR-085; no rule)

GIVEN two accounts belong to the same operator,

WHEN the second account requests the first account's ticket artifact,

THEN no object or passenger details are returned.

TS-076 — Till variance (Calculation; traces: FR-114, FR-116; no rule)

GIVEN USD 20 float plus USD 24 cash receipt less USD 9 payout,

WHEN the cashier counts USD 34,

THEN expected cash is USD 35 and variance is minus USD 1.

TS-077 — Wrong payment currency (Negative; traces: FR-071, FR-073; no rule)

GIVEN the fare is USD 24,

WHEN a verified response reports 24 in another currency without an approved conversion,

THEN no reservation is confirmed and a mismatch is recorded.

TS-078 — Exchange stock failure (Edge; traces: FR-063, FR-064, FR-090; no rule)

GIVEN the original ticket is valid but the replacement seat has just sold,

WHEN the exchange attempts to commit,

THEN the original remains valid and no replacement ticket issues.

### 23.17 Passenger self-service

TS-079 — Passenger search after midnight (Edge; traces: FR-029, FR-033; no rule)

GIVEN a published service starts on 10 December and reaches call 2 at 00:15 on 11 December,

WHEN the traveler searches call 2 departures for 11 December,

THEN the result displays that pickup and the correct original service date.

TS-080 — Expired price presentation (Negative; traces: FR-041, FR-043; no rule)

GIVEN a prior quote expired before checkout,

WHEN the passenger opens its payment screen,

THEN a replacement is displayed and payment waits for renewed acceptance.

TS-081 — Abandoned cancellation preview (Positive; traces: FR-094; no rule)

GIVEN two confirmed travelers share one PNR,

WHEN the purchaser views USD 9 refund eligibility and leaves,

THEN both tickets remain active with zero refunds.

### 23.18 Station continuity

TS-082 — Offline duplicate reconciliation (Edge; traces: FR-101, FR-103; no rule)

GIVEN a supervisor records one ticket twice on an outage sheet,

WHEN the station reconciles the sheet after recovery,

THEN one boarded entitlement and one exception appear.

| Scenario type | Count |
| --- | --- |
| Positive | 46 |
| Negative | 18 |
| Concurrency | 8 |
| Edge | 7 |
| Calculation | 3 |
| Total | 82 |

# 24. Project Scope and Implementation Phases

| Phase | Increment | Exit gate |
| --- | --- | --- |
| 1 | Operator identity, route calls, calendars, layouts and fares | One through trip publishes with consistent calls, seat grid and quote. |
| 2 | Search, guest retrieval, atomic holds, sales, payments and issue | Online and cash channels cannot double-sell; duplicate and late captures reconcile. |
| 3 | Changes, boarding, operations, communications and reports | Partial refund, exchange, duplicate scan and smaller-vehicle swap pass. |
| 4 | Pilot hardening and recovery | Operator completes bilingual ticket, print, load, restore and cutover exercises. |
| 5 | Rollout by station | Finance signs opening balances and local staff demonstrate shift close and incident handling. |

# 25. Risks and Mitigation

| Risk | Control and verification | Owner |
| --- | --- | --- |
| Same seat sold twice | Atomic per-leg claims; reproduce competing counter and online purchases. | Inventory lead |
| Funds received without a ticket | Unapplied receipt and reconciliation queue; exercise expiry boundary. | Finance lead |
| Wrong pickup on a loop | Identify occurrence and display exact location on ticket. | Planner |
| Bus swap loses a sold seat | Freeze affected inventory; reconcile every traveler and retain old revision. | Dispatcher |
| Station outage yields duplicate boarding | Use supervised manual manifest; reconcile exceptions before close. | Station supervisor |
| Untraceable cash | Currency-specific opening float, signed movements and independent variance review. | Finance lead |

# 26. Appendices

The appendices provide deployment, traceability, inventory and reference material. Appendices B, C, D, E and H are generated from the same requirement registry as Sections 7–23, so identifiers are consistent.

## Appendix A. Docker Compose Deployment Blueprint

Run web and ingress on the edge network; place API, worker, PostgreSQL, Redis and private object storage on isolated networks. Pin service images to approved digests, inject managed secrets and persist data volumes. Separate operator backups from the live storage namespace. Verify restoration with a current ticket and a settled booking before rollout.

| Service | State or dependency | Readiness |
| --- | --- | --- |
| web / api | Locale assets, auth configuration and database | Search a published fixture without exposing other tenants. |
| worker | Outbox and provider adapters | Claim a test job and record a deduplicated completion. |
| postgres | Persistent data and recovery log | Verify RLS, schema revision and allocation uniqueness. |
| redis / object store | Job coordination and private ticket artifacts | Confirm cache loss preserves inventory and public file listing is denied. |

### A.1 Compose service skeleton

The deployment team supplies the pinned image references, secret files and TLS ingress. The following internal service topology is the pilot baseline. Route the external provider adapter through an approved outbound gateway.

services:

web:

image: ${WEB_IMAGE}

networks: [edge, app]

api:

image: ${API_IMAGE}

env_file: ./secrets/api.env

networks: [app, data]

worker:

image: ${WORKER_IMAGE}

env_file: ./secrets/worker.env

networks: [data, outbound]

postgres:

image: ${POSTGRES_IMAGE}

env_file: ./secrets/postgres.env

volumes: ["pgdata:/var/lib/postgresql/data"]

networks: [data]

redis:

image: ${REDIS_IMAGE}

networks: [data]

objectstore:

image: ${MINIO_IMAGE}

command: ["server", "/data"]

env_file: ./secrets/objectstore.env

volumes: ["media:/data"]

networks: [data]

networks:

edge: {}

app: {internal: true}

data: {internal: true}

outbound: {}

volumes:

pgdata: {}

media: {}

## Appendix B. Requirements Traceability Matrix

Every mandatory functional requirement is mapped to business rules, database entities, API endpoints, UI screens, acceptance criteria, acceptance test cases and Given-When-Then scenarios. Optional requirements follow the same pattern when enabled.

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-001 | Isolate operators by session tenant | 1 | BR-IAM-01 | operators | API-IAM-005 | UI-IAM-01 | AC-001 | AT-001 ; TS-001 |
| FR-002 | Suspend new sales independently of existing travel | 1 | BR-IAM-01 | operators | API-IAM-003 | UI-IAM-01 | AC-002 | AT-002 |
| FR-003 | Revoke access when a staff account is disabled | 1 | BR-IAM-02 | staff | API-IAM-010 | UI-IAM-02 | AC-003 | AT-003 ; TS-002 |
| FR-004 | Require a second factor for privileged work | 1 | BR-IAM-02 | staff | API-IAM-008 | UI-IAM-02 | AC-004 | AT-004 |
| FR-005 | Restrict counter activity to assigned stations | 1 | — | assignments | API-IAM-013 | UI-IAM-03 | AC-005 | AT-005 ; TS-003 |
| FR-006 | Expire relief assignments at the scheduled instant | 1 | — | assignments | API-IAM-014 | UI-IAM-03 | AC-006 | AT-006 |
| FR-007 | Bind one signed-in principal to each session | 1 | — | sessions | API-IAM-019 | UI-IAM-04 | AC-007 | AT-007 ; TS-004 |
| FR-008 | Rotate refresh tokens after use | 1 | — | sessions | API-IAM-020 | UI-IAM-04 | AC-008 | AT-008 |
| FR-009 | Publish boarding address and local time zone per station | 1 | BR-NET-01 | stations | API-NET-002 | UI-NET-01 | AC-009 | AT-009 ; TS-005 |
| FR-010 | Retire a station from future route creation | 1 | BR-NET-01 | stations | API-NET-003 | UI-NET-01 | AC-010 | AT-010 |
| FR-011 | Version a route before changing its stopping pattern | 1 | BR-NET-02 | routes | API-NET-010 | UI-NET-02 | AC-011 | AT-011 ; TS-006 |
| FR-012 | Reject duplicate route revision numbers | 1 | BR-NET-02 | routes | API-NET-008 | UI-NET-02 | AC-012 | AT-012 |
| FR-013 | Distinguish repeated visits to the same station by stop occurrence | 1 | — | stop_calls | API-NET-013 | UI-NET-03 | AC-013 | AT-013 ; TS-007 |
| FR-014 | Validate boarding and alighting permissions | 1 | — | stop_calls | API-NET-014 | UI-NET-03 | AC-014 | AT-014 |
| FR-015 | Store distance for each consecutive route leg | 1 | — | distances | API-NET-018 | UI-NET-04 | AC-015 | AT-015 ; TS-008 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-016 | Reject nonpositive leg distances | 1 | — | distances | API-NET-019 | UI-NET-04 | AC-016 | AT-016 |
| FR-017 | Version seating layouts used by published departures | 1 | BR-FLT-01 | layouts | API-FLT-005 | UI-FLT-01 | AC-017 | AT-017 ; TS-009 |
| FR-018 | Require unique deck-row-column positions | 1 | BR-FLT-01 | layouts | API-FLT-003 | UI-FLT-01 | AC-018 | AT-018 |
| FR-019 | Identify sellable seats separately from aisles and driver space | 1 | BR-FLT-02 | seats | API-FLT-008 | UI-FLT-02 | AC-019 | AT-019 ; TS-010 |
| FR-020 | Preserve leading zeros on seat labels | 1 | BR-FLT-02 | seats | API-FLT-009 | UI-FLT-02 | AC-020 | AT-020 |
| FR-021 | Validate vehicle capacity against its assigned layout | 1 | — | vehicles | API-FLT-016 | UI-FLT-03 | AC-021 | AT-021 ; TS-011 |
| FR-022 | Remove unavailable vehicles from future assignment | 1 | — | vehicles | API-FLT-014 | UI-FLT-03 | AC-022 | AT-022 |
| FR-023 | Block a specific seat over a stated leg range | 1 | — | restrictions | API-FLT-019 | UI-FLT-04 | AC-023 | AT-023 ; TS-012 |
| FR-024 | Require resolution when blocking a sold seat | 1 | — | restrictions | API-FLT-020 | UI-FLT-04 | AC-024 | AT-024 |
| FR-025 | Generate departures only on selected operating days | 1 | BR-SCH-01 | calendars | API-SCH-002 | UI-SCH-01 | AC-025 | AT-025 ; TS-013 |
| FR-026 | Validate service date ranges | 1 | BR-SCH-01 | calendars | API-SCH-003 | UI-SCH-01 | AC-026 | AT-026 |
| FR-027 | Override the base calendar on one service date | 1 | BR-SCH-02 | exceptions | API-SCH-007 | UI-SCH-02 | AC-027 | AT-027 ; TS-014 |
| FR-028 | Reject conflicting overrides for one calendar date | 1 | BR-SCH-02 | exceptions | API-SCH-008 | UI-SCH-02 | AC-028 | AT-028 |
| FR-029 | Publish only departures with a validated timetable and layout | 1 | — | trips | API-SCH-015, API-SCH-017 | UI-SCH-03, UI-SCH-11 | AC-029 | AT-029 ; TS-015, TS-079 |
| FR-030 | Prevent simultaneous vehicle assignments | 1 | — | trips | API-SCH-016 | UI-SCH-03 | AC-030 | AT-030 |
| FR-031 | Preserve ordered instants across midnight | 1 | — | trip_calls | API-SCH-021 | UI-SCH-04 | AC-031 | AT-031 ; TS-016, TS-073 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-032 | Reject a stop departure earlier than its arrival | 1 | — | trip_calls | API-SCH-022 | UI-SCH-04 | AC-032 | AT-032 |
| FR-033 | Passenger departure search | 1 | — | trips, trip_calls, stop_calls, fare_rules | API-SCH-017 | UI-SCH-03, UI-SCH-11 | AC-033 | AT-033 ; TS-079 |
| FR-034 | Accessible availability view | 1 | — | leg_inventory, seats, restrictions | API-SCH-019 | UI-SCH-03, UI-INV-12 | AC-034 | AT-034 |
| FR-035 | Select the effective segment and class fare on service date | 1 | BR-FAR-01 | fare_rules | API-FAR-002 | UI-FAR-01 | AC-035 | AT-035 ; TS-017 |
| FR-036 | Resolve equally specific competing rules before publication | 1 | BR-FAR-01 | fare_rules | API-FAR-003 | UI-FAR-01 | AC-036 | AT-036 |
| FR-037 | Apply an eligible promotional discount once per qualifying passenger | 1 | BR-FAR-02 | promotions | API-FAR-007 | UI-FAR-02 | AC-037 | AT-037 ; TS-018 |
| FR-038 | Enforce the redemption ceiling at commit | 1 | BR-FAR-02 | promotions | API-FAR-008 | UI-FAR-02 | AC-038 | AT-038 |
| FR-039 | Apply a per-booking fee once irrespective of passenger count | 1 | — | fee_rules | API-FAR-012 | UI-FAR-03 | AC-039 | AT-039 ; TS-019, TS-069 |
| FR-040 | Snapshot fee refundability on confirmation | 1 | — | fee_rules | API-FAR-013 | UI-FAR-03 | AC-040 | AT-040 |
| FR-041 | Bind quote to itinerary, traveler mix, currency and expiry | 1 | — | quotes | API-FAR-018 | UI-FAR-04, UI-FAR-13 | AC-041 | AT-041 ; TS-020, TS-069, TS-080 |
| FR-042 | Display all mandatory charges before payment | 1 | — | quotes | API-FAR-017 | UI-FAR-04 | AC-042 | AT-042 |
| FR-043 | Price and expiry disclosure | 1 | — | quotes, fee_rules, promotions | API-FAR-018 | UI-FAR-04, UI-FAR-13 | AC-043 | AT-043 ; TS-020, TS-069, TS-080 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-044 | Allocate each seat-leg once across all sales channels | 2 | BR-INV-01 | leg_inventory | API-INV-002, API-SCH-019 | UI-INV-01, UI-SCH-03, UI-INV-12 | AC-044 | AT-044 ; TS-021, TS-061, TS-062 |
| FR-045 | Allow seat reuse on adjacent nonoverlapping journeys | 2 | BR-INV-01 | leg_inventory | API-INV-002, API-SCH-019 | UI-INV-01, UI-SCH-03, UI-INV-12 | AC-045 | AT-045 ; TS-021, TS-061, TS-062 |
| FR-046 | Create a time-limited hold for all requested seats in one transaction | 2 | BR-INV-02 | holds | API-INV-007 | UI-INV-02, UI-INV-12 | AC-046 | AT-046 ; TS-022, TS-061, TS-062, TS-063, TS-064, TS-065 |
| FR-047 | Use authoritative server time for expiry | 2 | BR-INV-02 | holds | API-INV-005 | UI-INV-02 | AC-047 | AT-047 |
| FR-048 | Expand each held seat range into consecutive legs | 2 | — | hold_items | API-INV-010 | UI-INV-03 | AC-048 | AT-048 ; TS-023, TS-063 |
| FR-049 | Reject a hold containing overlapping duplicate selections | 2 | — | hold_items | API-INV-010 | UI-INV-03 | AC-049 | AT-049 ; TS-023, TS-063 |
| FR-050 | Append attributable allocation and release events | 2 | — | inventory_events | API-INV-012 | UI-INV-04 | AC-050 | AT-050 ; TS-024, TS-065 |
| FR-051 | Release only inventory still owned by the expiring hold | 2 | — | inventory_events | API-INV-012 | UI-INV-04 | AC-051 | AT-051 ; TS-024, TS-065 |
| FR-052 | Verify contact ownership before exposing booking history | 2 | BR-CUS-01 | accounts | API-CUS-005 | UI-CUS-01 | AC-052 | AT-052 ; TS-025 |
| FR-053 | Keep passenger accounts separate across operators | 2 | BR-CUS-01 | accounts | API-CUS-003 | UI-CUS-01 | AC-053 | AT-053 |
| FR-054 | Support several named travelers booked by one contact | 2 | BR-CUS-02 | travelers | API-CUS-008 | UI-CUS-02 | AC-054 | AT-054 ; TS-026 |
| FR-055 | Preserve Khmer and Latin names on issue | 2 | BR-CUS-02 | travelers | API-CUS-009 | UI-CUS-02 | AC-055 | AT-055 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-056 | Capture a reachable service contact for guest bookings | 2 | — | contacts | API-CUS-013 | UI-CUS-03 | AC-056 | AT-056 ; TS-027 |
| FR-057 | Mask contact details on shared counters | 2 | — | contacts | API-CUS-014 | UI-CUS-03 | AC-057 | AT-057 |
| FR-058 | Maintain separate promotional and service preferences | 2 | — | preferences | API-CUS-018 | UI-CUS-04, UI-CUS-17 | AC-058 | AT-058 ; TS-028 |
| FR-059 | Evaluate current consent at dispatch | 2 | — | preferences | API-CUS-019 | UI-CUS-04, UI-CUS-17 | AC-059 | AT-059 |
| FR-060 | Guest retrieval challenge | 2 | — | sessions, contacts, bookings | API-IAM-022, API-BKG-006 | UI-AUT-01, UI-BKG-01, UI-PAY-14, UI-BKG-15 | AC-060 | AT-060 |
| FR-061 | Confirm only a valid hold with an accepted settlement | 2 | BR-BKG-01 | bookings | API-BKG-005 | UI-BKG-01 | AC-061 | AT-061 ; TS-029, TS-068, TS-075 |
| FR-062 | Do not disclose records on PNR alone | 2 | BR-BKG-01 | bookings | API-BKG-006 | UI-BKG-01, UI-PAY-14, UI-BKG-15 | AC-062 | AT-062 |
| FR-063 | Assign each traveler one entitlement for a specific trip segment | 2 | BR-BKG-02 | booking_items | API-BKG-009 | UI-BKG-02 | AC-063 | AT-063 ; TS-030, TS-078 |
| FR-064 | Retain item-level fare allocation on partial cancellation | 2 | BR-BKG-02 | booking_items | API-BKG-009 | UI-BKG-02 | AC-064 | AT-064 ; TS-030, TS-078 |
| FR-065 | Use the same inventory checks for assisted sales | 2 | — | counter_sales | API-BKG-012 | UI-BKG-03 | AC-065 | AT-065 ; TS-031 |
| FR-066 | Record the cashier and open shift on cash sales | 2 | — | counter_sales | API-BKG-011 | UI-BKG-03 | AC-066 | AT-066 |
| FR-067 | Retain a chronological reservation history | 2 | — | booking_events | API-BKG-015 | UI-BKG-04 | AC-067 | AT-067 ; TS-032 |
| FR-068 | Correlate retries with the original reservation action | 2 | — | booking_events | API-BKG-015 | UI-BKG-04 | AC-068 | AT-068 ; TS-032 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-069 | Bind each payment attempt to the expected amount and currency | 2 | BR-PAY-01 | payment_intents | API-PAY-003 | UI-PAY-01, UI-PAY-14 | AC-069 | AT-069 ; TS-033, TS-067, TS-068 |
| FR-070 | Reuse the initial result for identical payment retries | 2 | BR-PAY-01 | payment_intents | API-PAY-002 | UI-PAY-01 | AC-070 | AT-070 |
| FR-071 | Authenticate and deduplicate provider notifications | 2 | BR-PAY-02 | provider_events | API-PAY-007 | UI-PAY-02 | AC-071 | AT-071 ; TS-034, TS-066, TS-067, TS-077 |
| FR-072 | Quarantine unmatched provider events for reconciliation | 2 | BR-PAY-02 | provider_events | API-PAY-006 | UI-PAY-02 | AC-072 | AT-072 |
| FR-073 | Record captured funds even if the hold has expired | 2 | — | settlements | API-PAY-010 | UI-PAY-03 | AC-073 | AT-073 ; TS-035, TS-064, TS-066, TS-077 |
| FR-074 | Reconcile currency using a stored exchange-rate snapshot | 2 | — | settlements | API-PAY-009 | UI-PAY-03 | AC-074 | AT-074 |
| FR-075 | Track unmatched or late captures to a documented outcome | 2 | — | reconciliation_cases | API-PAY-015 | UI-PAY-04 | AC-075 | AT-075 ; TS-036 |
| FR-076 | Require independent evidence before marking a variance resolved | 2 | — | reconciliation_cases | API-PAY-013 | UI-PAY-04 | AC-076 | AT-076 |
| FR-077 | Issue exactly one active ticket per confirmed entitlement | 2 | BR-TKT-01 | tickets | API-TKT-005 | UI-TKT-01 | AC-077 | AT-077 ; TS-037, TS-072 |
| FR-078 | Preserve superseded revisions on exchange | 2 | BR-TKT-01 | tickets | API-TKT-006 | UI-TKT-01 | AC-078 | AT-078 |
| FR-079 | Use an opaque verifiable boarding credential without embedded passenger contact | 2 | BR-TKT-02 | ticket_tokens | API-TKT-010 | UI-TKT-02 | AC-079 | AT-079 ; TS-038 |
| FR-080 | Invalidate a replaced credential | 2 | BR-TKT-02 | ticket_tokens | API-TKT-009 | UI-TKT-02 | AC-080 | AT-080 |
| FR-081 | Produce printable and mobile tickets with local boarding details | 2 | — | artifacts | API-TKT-013 | UI-TKT-03, UI-BKG-15, UI-TKT-18 | AC-081 | AT-081 ; TS-039, TS-075 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-082 | Regenerate a ticket from the issued snapshot | 2 | — | artifacts | API-TKT-012 | UI-TKT-03 | AC-082 | AT-082 |
| FR-083 | Track ticket delivery separately from issuance | 2 | — | delivery_attempts | API-TKT-016 | UI-TKT-04 | AC-083 | AT-083 ; TS-040 |
| FR-084 | Retry delivery without creating another travel entitlement | 2 | — | delivery_attempts | API-TKT-015 | UI-TKT-04 | AC-084 | AT-084 |
| FR-085 | Portable boarding pass | 2 | — | tickets, artifacts, delivery_attempts | API-TKT-013, API-TKT-016 | UI-TKT-03, UI-BKG-15, UI-TKT-18, UI-TKT-04 | AC-085 | AT-085 ; TS-039, TS-040, TS-075 |
| FR-086 | Version cancellation terms and bind the applicable policy to sale | 3 | BR-CHG-01 | policies | API-CHG-002 | UI-CHG-01 | AC-086 | AT-086 ; TS-041 |
| FR-087 | Evaluate cutoff at the boarding stop departure | 3 | BR-CHG-01 | policies | API-CHG-003 | UI-CHG-01 | AC-087 | AT-087 |
| FR-088 | Cancel selected eligible items without voiding the group | 3 | BR-CHG-02 | cancellations | API-CHG-010 | UI-CHG-02, UI-CHG-16 | AC-088 | AT-088 ; TS-042, TS-070, TS-071 |
| FR-089 | Serialize cancellation against boarding | 3 | BR-CHG-02 | cancellations | API-CHG-008 | UI-CHG-02 | AC-089 | AT-089 |
| FR-090 | Secure replacement inventory before relinquishing the original | 3 | — | exchanges | API-CHG-017 | UI-CHG-03, UI-CHG-16 | AC-090 | AT-090 ; TS-043, TS-078 |
| FR-091 | Collect approved positive fare differences before exchange commits | 3 | — | exchanges | API-CHG-015 | UI-CHG-03 | AC-091 | AT-091 |
| FR-092 | Compute refund from paid refundable components less penalty | 3 | — | refunds | API-CHG-024 | UI-CHG-04 | AC-092 | AT-092 ; TS-044, TS-070 |
| FR-093 | Cap cumulative refunds against the captured amount | 3 | — | refunds | API-CHG-022 | UI-CHG-04 | AC-093 | AT-093 |
| FR-094 | Change preview and confirmation | 3 | — | booking_items, policies, quotes | API-CHG-012, API-CHG-019 | UI-CHG-02, UI-CHG-03 | AC-094 | AT-094 ; TS-081 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-095 | Generate a boarding list specific to trip and pickup stop | 3 | BR-BRD-01 | manifests | API-BRD-005 | UI-BRD-01 | AC-095 | AT-095 ; TS-045, TS-073 |
| FR-096 | Stamp every manifest snapshot with its revision and generation time | 3 | BR-BRD-01 | manifests | API-BRD-003 | UI-BRD-01 | AC-096 | AT-096 |
| FR-097 | Limit scanner access to its assigned trip and active shift | 3 | BR-BRD-02 | device_assignments | API-BRD-008 | UI-BRD-02 | AC-097 | AT-097 ; TS-046 |
| FR-098 | Revoke a lost device from connected access | 3 | BR-BRD-02 | device_assignments | API-BRD-009 | UI-BRD-02 | AC-098 | AT-098 |
| FR-099 | Accept a current ticket once at its authorized boarding point | 3 | — | scans | API-BRD-014 | UI-BRD-03 | AC-099 | AT-099 ; TS-047, TS-071, TS-072 |
| FR-100 | Reject wrong-trip and wrong-stop scans explicitly | 3 | — | scans | API-BRD-013 | UI-BRD-03 | AC-100 | AT-100 |
| FR-101 | Record manual boarding corrections with a supervisor reason | 3 | — | boarding_events | API-BRD-018 | UI-BRD-04 | AC-101 | AT-101 ; TS-048, TS-082 |
| FR-102 | Distinguish missed boarding from cancellation | 3 | — | boarding_events | API-BRD-017 | UI-BRD-04 | AC-102 | AT-102 |
| FR-103 | Station outage reconciliation | 3 | — | manifests, boarding_events, scans | API-BRD-005, API-BRD-018 | UI-BRD-01, UI-BRD-04 | AC-103 | AT-103 ; TS-045, TS-048, TS-073, TS-082 |
| FR-104 | Record delays and cancellations against the affected trip | 3 | BR-OPS-01 | incidents | API-OPS-005 | UI-OPS-01 | AC-104 | AT-104 ; TS-049 |
| FR-105 | Show original and revised times together | 3 | BR-OPS-01 | incidents | API-OPS-003 | UI-OPS-01 | AC-105 | AT-105 |
| FR-106 | Revalidate seat and accessibility attributes on vehicle replacement | 3 | BR-OPS-02 | swaps | API-OPS-011 | UI-OPS-02 | AC-106 | AT-106 ; TS-050, TS-074 |
| FR-107 | Pause affected sales during swap reconciliation | 3 | BR-OPS-02 | swaps | API-OPS-009 | UI-OPS-02 | AC-107 | AT-107 |
| FR-108 | Offer verified alternatives to displaced travelers | 3 | — | reaccommodations | API-OPS-017 | UI-OPS-03 | AC-108 | AT-108 ; TS-051, TS-074 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-109 | Retain an auditable decline and eligible refund path | 3 | — | reaccommodations | API-OPS-015 | UI-OPS-03 | AC-109 | AT-109 |
| FR-110 | Notify only affected active travelers once per disruption revision | 3 | — | notices | API-OPS-023 | UI-OPS-04 | AC-110 | AT-110 ; TS-052 |
| FR-111 | Publish Khmer and English notice versions independently | 3 | — | notices | API-OPS-021 | UI-OPS-04 | AC-111 | AT-111 |
| FR-112 | Prevent overlapping open till shifts for one cashier and till | 3 | BR-FIN-01 | shifts | API-FIN-006 | UI-FIN-01 | AC-112 | AT-112 ; TS-053 |
| FR-113 | Keep drawer totals separate by tender currency | 3 | BR-FIN-01 | shifts | API-FIN-005 | UI-FIN-01 | AC-113 | AT-113 |
| FR-114 | Record immutable receipts and authorized cash payouts | 3 | BR-FIN-02 | cash_movements | API-FIN-010 | UI-FIN-02 | AC-114 | AT-114 ; TS-054, TS-076 |
| FR-115 | Correct erroneous cash entries through linked reversals | 3 | BR-FIN-02 | cash_movements | API-FIN-009 | UI-FIN-02 | AC-115 | AT-115 |
| FR-116 | Calculate variance from counted cash less expected cash | 3 | — | closings | API-FIN-015 | UI-FIN-03 | AC-116 | AT-116 ; TS-055, TS-076 |
| FR-117 | Require supervisor disposition of nonzero variances | 3 | — | closings | API-FIN-013 | UI-FIN-03 | AC-117 | AT-117 |
| FR-118 | Export balanced postings per event and currency | 3 | — | journal_exports | API-FIN-019 | UI-FIN-04 | AC-118 | AT-118 ; TS-056 |
| FR-119 | Reuse event references on export replay | 3 | — | journal_exports | API-FIN-018 | UI-FIN-04 | AC-119 | AT-119 |
| FR-120 | Record operator, actor, reason and time for privileged overrides | 3 | BR-AUD-01 | audit_events | API-AUD-002 | UI-AUD-01 | AC-120 | AT-120 ; TS-057 |
| FR-121 | Exclude payment secrets from audit details | 3 | BR-AUD-01 | audit_events | API-AUD-002 | UI-AUD-01 | AC-121 | AT-121 ; TS-057 |
| FR-122 | Apply the requester's operator and station scope to every report | 3 | BR-AUD-02 | report_runs | API-AUD-007 | UI-AUD-02 | AC-122 | AT-122 ; TS-058 |

Appendix B. Requirements Traceability Matrix

| Req ID | Title | Phase | Business rules | Database entities | API endpoints | UI screens | AC | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FR-123 | Reproduce report totals at a recorded cutoff | 3 | BR-AUD-02 | report_runs | API-AUD-005 | UI-AUD-02 | AC-123 | AT-123 |
| FR-124 | Queue booking confirmations and notices independently of checkout success | 3 | — | messages | API-AUD-011 | UI-AUD-03 | AC-124 | AT-124 ; TS-059 |
| FR-125 | Suppress repeated dispatch of the same occurrence | 3 | — | messages | API-AUD-010 | UI-AUD-03 | AC-125 | AT-125 |
| FR-126 | Stage and validate timetable and fleet imports before publication | 3 | — | imports | API-AUD-016 | UI-AUD-04 | AC-126 | AT-126 ; TS-060 |
| FR-127 | Use stable source identifiers on replay | 3 | — | imports | API-AUD-017 | UI-AUD-04 | AC-127 | AT-127 |
| FR-128 | Leg load calculation | 3 | — | leg_inventory, booking_items, trip_calls | API-AUD-007 | UI-AUD-02 | AC-128 | AT-128 ; TS-058 |

## Appendix C. Database Data Dictionary Catalogue

The complete column-level data dictionary is Section 10.2 (60 tables). This catalogue indexes every table with its module, kind, column count and the number of the subsection that defines it.

| Table | Module | Kind | Specific columns | Defined in | Description |
| --- | --- | --- | --- | --- | --- |
| operators | M01 Operator identity and access | master | 4 | 10.2.1 | Operators for operator identity and access. |
| staff | M01 Operator identity and access | master | 4 | 10.2.2 | Staff for operator identity and access. |
| assignments | M01 Operator identity and access | master | 5 | 10.2.3 | Assignments for operator identity and access. |
| sessions | M01 Operator identity and access | master | 7 | 10.2.4 | Sessions for operator identity and access. |
| stations | M02 Stations and route patterns | master | 5 | 10.2.5 | Stations for stations and route patterns. |
| routes | M02 Stations and route patterns | master | 4 | 10.2.6 | Routes for stations and route patterns. |
| stop_calls | M02 Stations and route patterns | master | 5 | 10.2.7 | Stop calls for stations and route patterns. |
| distances | M02 Stations and route patterns | master | 3 | 10.2.8 | Distances for stations and route patterns. |
| layouts | M03 Fleet and seat layouts | master | 4 | 10.2.9 | Layouts for fleet and seat layouts. |
| seats | M03 Fleet and seat layouts | master | 7 | 10.2.10 | Seats for fleet and seat layouts. |
| vehicles | M03 Fleet and seat layouts | master | 5 | 10.2.11 | Vehicles for fleet and seat layouts. |
| restrictions | M03 Fleet and seat layouts | master | 7 | 10.2.12 | Restrictions for fleet and seat layouts. |
| calendars | M04 Timetables and departures | master | 4 | 10.2.13 | Calendars for timetables and departures. |
| exceptions | M04 Timetables and departures | master | 3 | 10.2.14 | Exceptions for timetables and departures. |
| trips | M04 Timetables and departures | doc | 8 | 10.2.15 | Trips for timetables and departures. |

Appendix C. Database Data Dictionary Catalogue

| Table | Module | Kind | Specific columns | Defined in | Description |
| --- | --- | --- | --- | --- | --- |
| trip_calls | M04 Timetables and departures | master | 6 | 10.2.16 | Trip calls for timetables and departures. |
| fare_rules | M05 Fares and quotations | master | 8 | 10.2.17 | Fare rules for fares and quotations. |
| promotions | M05 Fares and quotations | master | 5 | 10.2.18 | Promotions for fares and quotations. |
| fee_rules | M05 Fares and quotations | master | 4 | 10.2.19 | Fee rules for fares and quotations. |
| quotes | M05 Fares and quotations | master | 8 | 10.2.20 | Quotes for fares and quotations. |
| leg_inventory | M06 Availability and seat holds | master | 7 | 10.2.21 | Leg inventory for availability and seat holds. |
| holds | M06 Availability and seat holds | doc | 6 | 10.2.22 | Holds for availability and seat holds. |
| hold_items | M06 Availability and seat holds | master | 5 | 10.2.23 | Hold items for availability and seat holds. |
| inventory_events | M06 Availability and seat holds | ledger | 6 | 10.2.24 | Inventory events for availability and seat holds. |
| accounts | M07 Passenger identity and contact | master | 4 | 10.2.25 | Accounts for passenger identity and contact. |
| travelers | M07 Passenger identity and contact | master | 4 | 10.2.26 | Travelers for passenger identity and contact. |
| contacts | M07 Passenger identity and contact | master | 5 | 10.2.27 | Contacts for passenger identity and contact. |
| preferences | M07 Passenger identity and contact | master | 5 | 10.2.28 | Preferences for passenger identity and contact. |
| bookings | M08 Reservations and sales channels | doc | 10 | 10.2.29 | Bookings for reservations and sales channels. |
| booking_items | M08 Reservations and sales channels | master | 8 | 10.2.30 | Booking items for reservations and sales channels. |
| counter_sales | M08 Reservations and sales channels | master | 4 | 10.2.31 | Counter sales for reservations and sales channels. |
| booking_events | M08 Reservations and sales channels | ledger | 6 | 10.2.32 | Booking events for reservations and sales channels. |

Appendix C. Database Data Dictionary Catalogue

| Table | Module | Kind | Specific columns | Defined in | Description |
| --- | --- | --- | --- | --- | --- |
| payment_intents | M09 Payments and reconciliation | doc | 6 | 10.2.33 | Payment intents for payments and reconciliation. |
| provider_events | M09 Payments and reconciliation | ledger | 4 | 10.2.34 | Provider events for payments and reconciliation. |
| settlements | M09 Payments and reconciliation | ledger | 7 | 10.2.35 | Settlements for payments and reconciliation. |
| reconciliation_cases | M09 Payments and reconciliation | doc | 6 | 10.2.36 | Reconciliation cases for payments and reconciliation. |
| tickets | M10 Ticket issue and verification | doc | 5 | 10.2.37 | Tickets for ticket issue and verification. |
| ticket_tokens | M10 Ticket issue and verification | master | 3 | 10.2.38 | Ticket tokens for ticket issue and verification. |
| artifacts | M10 Ticket issue and verification | master | 5 | 10.2.39 | Artifacts for ticket issue and verification. |
| delivery_attempts | M10 Ticket issue and verification | ledger | 4 | 10.2.40 | Delivery attempts for ticket issue and verification. |
| policies | M11 Cancellation and exchange | master | 4 | 10.2.41 | Policies for cancellation and exchange. |
| cancellations | M11 Cancellation and exchange | master | 5 | 10.2.42 | Cancellations for cancellation and exchange. |
| exchanges | M11 Cancellation and exchange | doc | 4 | 10.2.43 | Exchanges for cancellation and exchange. |
| refunds | M11 Cancellation and exchange | doc | 9 | 10.2.44 | Refunds for cancellation and exchange. |
| manifests | M12 Boarding and manifests | master | 5 | 10.2.45 | Manifests for boarding and manifests. |
| device_assignments | M12 Boarding and manifests | master | 4 | 10.2.46 | Device assignments for boarding and manifests. |
| scans | M12 Boarding and manifests | ledger | 6 | 10.2.47 | Scans for boarding and manifests. |
| boarding_events | M12 Boarding and manifests | ledger | 4 | 10.2.48 | Boarding events for boarding and manifests. |
| incidents | M13 Disruptions and vehicle changes | doc | 4 | 10.2.49 | Incidents for disruptions and vehicle changes. |

Appendix C. Database Data Dictionary Catalogue

| Table | Module | Kind | Specific columns | Defined in | Description |
| --- | --- | --- | --- | --- | --- |
| swaps | M13 Disruptions and vehicle changes | doc | 4 | 10.2.50 | Swaps for disruptions and vehicle changes. |
| reaccommodations | M13 Disruptions and vehicle changes | master | 5 | 10.2.51 | Reaccommodations for disruptions and vehicle changes. |
| notices | M13 Disruptions and vehicle changes | master | 4 | 10.2.52 | Notices for disruptions and vehicle changes. |
| shifts | M14 Cash shifts and accounting export | doc | 5 | 10.2.53 | Shifts for cash shifts and accounting export. |
| cash_movements | M14 Cash shifts and accounting export | ledger | 5 | 10.2.54 | Cash movements for cash shifts and accounting export. |
| closings | M14 Cash shifts and accounting export | master | 5 | 10.2.55 | Closings for cash shifts and accounting export. |
| journal_exports | M14 Cash shifts and accounting export | master | 6 | 10.2.56 | Journal exports for cash shifts and accounting export. |
| audit_events | M15 Audit, reporting and service messages | ledger | 5 | 10.2.57 | Audit events for audit, reporting and service messages. |
| report_runs | M15 Audit, reporting and service messages | master | 5 | 10.2.58 | Report runs for audit, reporting and service messages. |
| messages | M15 Audit, reporting and service messages | master | 5 | 10.2.59 | Messages for audit, reporting and service messages. |
| imports | M15 Audit, reporting and service messages | doc | 5 | 10.2.60 | Imports for audit, reporting and service messages. |

## Appendix D. API Endpoint Inventory

The API exposes 294 endpoints across 61 resources. The table summarizes endpoints per module; full specifications are in Section 15.

| Module | Resources | Endpoints | ID range | Idempotent endpoints |
| --- | --- | --- | --- | --- |
| M01 Operator identity and access | operators, staff, assignments, sessions, auth | 23 | API-IAM-001 – API-IAM-023 | 0 |
| M02 Stations and route patterns | stations, routes, stop_calls, distances | 21 | API-NET-001 – API-NET-021 | 0 |
| M03 Fleet and seat layouts | layouts, seats, vehicles, restrictions | 22 | API-FLT-001 – API-FLT-022 | 0 |
| M04 Timetables and departures | calendars, exceptions, trips, trip_calls | 24 | API-SCH-001 – API-SCH-024 | 1 |
| M05 Fares and quotations | fare_rules, promotions, fee_rules, quotes | 19 | API-FAR-001 – API-FAR-019 | 0 |
| M06 Availability and seat holds | leg_inventory, holds, hold_items, inventory_events | 12 | API-INV-001 – API-INV-012 | 2 |
| M07 Passenger identity and contact | accounts, travelers, contacts, preferences | 21 | API-CUS-001 – API-CUS-021 | 0 |
| M08 Reservations and sales channels | bookings, booking_items, counter_sales, booking_events | 15 | API-BKG-001 – API-BKG-015 | 2 |
| M09 Payments and reconciliation | payment_intents, provider_events, settlements, reconciliation_cases | 16 | API-PAY-001 – API-PAY-016 | 2 |
| M10 Ticket issue and verification | tickets, ticket_tokens, artifacts, delivery_attempts | 16 | API-TKT-001 – API-TKT-016 | 1 |
| M11 Cancellation and exchange | policies, cancellations, exchanges, refunds | 25 | API-CHG-001 – API-CHG-025 | 4 |
| M12 Boarding and manifests | manifests, device_assignments, scans, boarding_events | 19 | API-BRD-001 – API-BRD-019 | 1 |
| M13 Disruptions and vehicle changes | incidents, swaps, reaccommodations, notices | 24 | API-OPS-001 – API-OPS-024 | 0 |
| M14 Cash shifts and accounting export | shifts, cash_movements, closings, journal_exports | 19 | API-FIN-001 – API-FIN-019 | 0 |
| M15 Audit, reporting and service messages | audit_events, report_runs, messages, imports | 18 | API-AUD-001 – API-AUD-018 | 1 |

## Appendix E. UI Screen Inventory and Navigation Map

The sidebar hierarchy, screen inventory and routes are specified in Sections 14.1 and 14.3. The table below groups screens by top-level navigation entry.

| Navigation group | Screens |
| --- | --- |
| Operator identity and access > Operators | Operator identity and access > Operators (UI-IAM-01) |
| Operator identity and access > Staff | Operator identity and access > Staff (UI-IAM-02) |
| Operator identity and access > Assignments | Operator identity and access > Assignments (UI-IAM-03) |
| Operator identity and access > Sessions | Operator identity and access > Sessions (UI-IAM-04) |
| Stations and route patterns > Stations | Stations and route patterns > Stations (UI-NET-01) |
| Stations and route patterns > Routes | Stations and route patterns > Routes (UI-NET-02) |
| Stations and route patterns > Stop calls | Stations and route patterns > Stop calls (UI-NET-03) |
| Stations and route patterns > Distances | Stations and route patterns > Distances (UI-NET-04) |
| Fleet and seat layouts > Layouts | Fleet and seat layouts > Layouts (UI-FLT-01) |
| Fleet and seat layouts > Seats | Fleet and seat layouts > Seats (UI-FLT-02) |
| Fleet and seat layouts > Vehicles | Fleet and seat layouts > Vehicles (UI-FLT-03) |
| Fleet and seat layouts > Restrictions | Fleet and seat layouts > Restrictions (UI-FLT-04) |
| Timetables and departures > Calendars | Timetables and departures > Calendars (UI-SCH-01) |
| Timetables and departures > Exceptions | Timetables and departures > Exceptions (UI-SCH-02) |
| Timetables and departures > Trips | Timetables and departures > Trips (UI-SCH-03) |
| Timetables and departures > Trip calls | Timetables and departures > Trip calls (UI-SCH-04) |
| Fares and quotations > Fare rules | Fares and quotations > Fare rules (UI-FAR-01) |
| Fares and quotations > Promotions | Fares and quotations > Promotions (UI-FAR-02) |
| Fares and quotations > Fee rules | Fares and quotations > Fee rules (UI-FAR-03) |
| Fares and quotations > Quotes | Fares and quotations > Quotes (UI-FAR-04) |
| Availability and seat holds > Leg inventory | Availability and seat holds > Leg inventory (UI-INV-01) |
| Availability and seat holds > Holds | Availability and seat holds > Holds (UI-INV-02) |
| Availability and seat holds > Hold items | Availability and seat holds > Hold items (UI-INV-03) |
| Availability and seat holds > Inventory events | Availability and seat holds > Inventory events (UI-INV-04) |
| Passenger identity and contact > Accounts | Passenger identity and contact > Accounts (UI-CUS-01) |

Appendix E. UI Screen Inventory and Navigation Map

| Navigation group | Screens |
| --- | --- |
| Passenger identity and contact > Travelers | Passenger identity and contact > Travelers (UI-CUS-02) |
| Passenger identity and contact > Contacts | Passenger identity and contact > Contacts (UI-CUS-03) |
| Passenger identity and contact > Preferences | Passenger identity and contact > Preferences (UI-CUS-04) |
| Reservations and sales channels > Bookings | Reservations and sales channels > Bookings (UI-BKG-01) |
| Reservations and sales channels > Booking items | Reservations and sales channels > Booking items (UI-BKG-02) |
| Reservations and sales channels > Counter sales | Reservations and sales channels > Counter sales (UI-BKG-03) |
| Reservations and sales channels > Booking events | Reservations and sales channels > Booking events (UI-BKG-04) |
| Payments and reconciliation > Payment intents | Payments and reconciliation > Payment intents (UI-PAY-01) |
| Payments and reconciliation > Provider events | Payments and reconciliation > Provider events (UI-PAY-02) |
| Payments and reconciliation > Settlements | Payments and reconciliation > Settlements (UI-PAY-03) |
| Payments and reconciliation > Reconciliation cases | Payments and reconciliation > Reconciliation cases (UI-PAY-04) |
| Ticket issue and verification > Tickets | Ticket issue and verification > Tickets (UI-TKT-01) |
| Ticket issue and verification > Ticket tokens | Ticket issue and verification > Ticket tokens (UI-TKT-02) |
| Ticket issue and verification > Artifacts | Ticket issue and verification > Artifacts (UI-TKT-03) |
| Ticket issue and verification > Delivery attempts | Ticket issue and verification > Delivery attempts (UI-TKT-04) |
| Cancellation and exchange > Policies | Cancellation and exchange > Policies (UI-CHG-01) |
| Cancellation and exchange > Cancellations | Cancellation and exchange > Cancellations (UI-CHG-02) |
| Cancellation and exchange > Exchanges | Cancellation and exchange > Exchanges (UI-CHG-03) |
| Cancellation and exchange > Refunds | Cancellation and exchange > Refunds (UI-CHG-04) |
| Boarding and manifests > Manifests | Boarding and manifests > Manifests (UI-BRD-01) |
| Boarding and manifests > Device assignments | Boarding and manifests > Device assignments (UI-BRD-02) |
| Boarding and manifests > Scans | Boarding and manifests > Scans (UI-BRD-03) |
| Boarding and manifests > Boarding events | Boarding and manifests > Boarding events (UI-BRD-04) |
| Disruptions and vehicle changes > Incidents | Disruptions and vehicle changes > Incidents (UI-OPS-01) |
| Disruptions and vehicle changes > Swaps | Disruptions and vehicle changes > Swaps (UI-OPS-02) |
| Disruptions and vehicle changes > Reaccommodations | Disruptions and vehicle changes > Reaccommodations (UI-OPS-03) |
| Disruptions and vehicle changes > Notices | Disruptions and vehicle changes > Notices (UI-OPS-04) |
| Cash shifts and accounting export > Shifts | Cash shifts and accounting export > Shifts (UI-FIN-01) |

Appendix E. UI Screen Inventory and Navigation Map

| Navigation group | Screens |
| --- | --- |
| Cash shifts and accounting export > Cash movements | Cash shifts and accounting export > Cash movements (UI-FIN-02) |
| Cash shifts and accounting export > Closings | Cash shifts and accounting export > Closings (UI-FIN-03) |
| Cash shifts and accounting export > Journal exports | Cash shifts and accounting export > Journal exports (UI-FIN-04) |
| Audit, reporting and service messages > Audit events | Audit, reporting and service messages > Audit events (UI-AUD-01) |
| Audit, reporting and service messages > Report runs | Audit, reporting and service messages > Report runs (UI-AUD-02) |
| Audit, reporting and service messages > Messages | Audit, reporting and service messages > Messages (UI-AUD-03) |
| Audit, reporting and service messages > Imports | Audit, reporting and service messages > Imports (UI-AUD-04) |
| Passenger travel > Find a bus | Passenger travel > Find a bus (UI-SCH-11) |
| Passenger travel > Choose seats | Passenger travel > Choose seats (UI-INV-12) |
| Passenger travel > Fare review | Passenger travel > Fare review (UI-FAR-13) |
| Passenger travel > Checkout | Passenger travel > Checkout (UI-PAY-14) |
| Passenger travel > Manage booking | Passenger travel > Manage booking (UI-BKG-15) |
| Passenger travel > Change a trip | Passenger travel > Change a trip (UI-CHG-16) |
| Passenger travel > Passenger profile | Passenger travel > Passenger profile (UI-CUS-17) |
| Passenger travel > Mobile ticket | Passenger travel > Mobile ticket (UI-TKT-18) |
| Login | Login (UI-AUT-01) |

## Appendix F. Settlement and Accounting Export

The finance owner approves currency-specific mappings and revenue recognition before production.

Example clearing and liability accounts

| Code | Account | Type | Normal balance | Group |
| --- | --- | --- | --- | --- |
| 100 | Cash or PSP clearing | Asset | DR | No |
| 230 | Passenger advances | Liability | CR | No |
| 240 | Unapplied receipts | Liability | CR | No |
| 410 | Recognized travel revenue | Income | CR | No |

| Example | Transaction | Trigger and transaction boundary | Debit | Credit | Balanced | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| EX-01 | Collect confirmed sale | Matched USD 24 tender | 100 Cash or PSP clearing 24.00 | 230 Passenger advances 24.00 | Yes | Release advance to revenue under approved policy. |
| EX-02 | Refund unearned fare | One accepted USD 9 refund before travel | 230 Passenger advances 9.00 | 100 Cash or PSP clearing 9.00 | Yes | USD 15 remains from original USD 24. |
| EX-03 | Capture after expiry | Late USD 24 capture | 100 Cash or PSP clearing 24.00 | 240 Unapplied receipts 24.00 | Yes | Reconcile without creating a confirmed ticket. |
| EX-04 | Recognize remaining advance | Service and fee recognition criteria met | 230 Passenger advances 15.00 | 410 Recognized travel revenue 15.00 | Yes | Illustrative remaining advance after EX-02; timing requires finance approval. |

Link every export to a unique settlement or refund event. Repeated exports retain stable source references.

## Appendix G. Document Numbering Conventions

Use an internal UUID for each booking and a separate operator-scoped, case-normalized locator such as OB7K4M. Generate locators with collision retries under a database uniqueness constraint. Ticket serials and revisions are distinct from PNRs. A receipt reprint retains the original document number and currency; a reversal receives a new number linked to the original.

## Appendix H. Business Document Status Transitions

Allowed transitions for every document table. Any other transition returns 409 INVALID_STATE. The status CHECK constraint of each table lists exactly these states.

| Document table | Module | Allowed transitions |
| --- | --- | --- |
| trips | M04 Timetables and departures | draft → published → boarding → departed → completed; published → cancelled |
| holds | M06 Availability and seat holds | active → consumed; active → expired; active → released |
| bookings | M08 Reservations and sales channels | pending → confirmed → completed; pending → expired; confirmed → cancelled |
| payment_intents | M09 Payments and reconciliation | pending → captured; pending → failed; pending → cancelled |
| reconciliation_cases | M09 Payments and reconciliation | open → investigating → resolved |
| tickets | M10 Ticket issue and verification | issued → boarded; issued → superseded; issued → void |
| exchanges | M11 Cancellation and exchange | proposed → secured → committed; proposed → aborted; secured → aborted |
| refunds | M11 Cancellation and exchange | requested → approved → submitted → paid; requested → rejected; submitted → reconciliation |
| incidents | M13 Disruptions and vehicle changes | open → resolved |
| swaps | M13 Disruptions and vehicle changes | draft → frozen → committed; frozen → aborted |
| shifts | M14 Cash shifts and accounting export | open → counted → closed |
| imports | M15 Audit, reporting and service messages | staged → validated → committed; staged → rejected |

Holds lifecycle

Tickets lifecycle

## Appendix I. Sample Business Data and Transaction Scenarios

All people, schedules, operator codes and prices in these fixtures are fictional. Operator PP01 runs service T01 on 10 December 2026. Its example calls are Phnom Penh (PP), Battambang (BTB) and Siem Reap (SR). A passenger booking on 9 December at 09:00 for travelers Sok Dara and Chan Lina holds seats 04A and 04B for the 08:00 departure the next day. The route is for testing segment logic.

| Fixture | Input | Expected result |
| --- | --- | --- |
| Two through travelers | 2 seats × 2 legs | 4 occupied seat-legs, 2 tickets, 1 PNR |
| Sale | 2 × (USD 12 − USD 1) + USD 2 fee | USD 24; equivalent KHR 96,000 at example rate 4,000 |
| Partial cancellation | USD 11 refundable item − USD 2 penalty | USD 9 refund; USD 15 retained; second traveler active |
| Tax configuration exercise | USD 10 taxable test base × illustrative 10% | USD 1 test tax; independent of the untaxed booking fixture |
| Expected cash | USD 20 opening + USD 24 sale − USD 9 cash refund | USD 35 expected; USD 34 counted; variance −USD 1 |
| Offered capacity | 2 sellable seats × 2 legs; 4 sold seat-legs | 100% load on both legs |

## Appendix J. Environment Variable and Configuration Specifications

| Configuration | Example / source | Behavior |
| --- | --- | --- |
| DEFAULT_TIMEZONE | Asia/Phnom_Penh | Persist instants in UTC and render station-local times. |
| HOLD_TTL_SECONDS | 600 pilot example | Snapshot expiry at acquisition; check database clock. |
| DATABASE_URL / QUEUE_URL | Secret references | Private service endpoints with separate app and worker identities. |
| PSP_MERCHANT / WEBHOOK_KEY | Provider-specific secrets | Isolate operator merchants and rotate callback credentials. |
| TICKET_KEY_ID / OBJECT_BUCKET | Deployment-approved key and private bucket | Scope ticket issuance, artifact retrieval and key rotation. |
| DEFAULT_LOCALE / CURRENCIES | en, km / USD, KHR | Independent effective-dated fares, tax, conversion and rounding. |

## Appendix K. Business Document Templates

The passenger ticket carries operator, PNR, traveler display name, active ticket serial and revision, route, journey date, local times, exact pickup and drop-off, seat label and QR credential. A cash receipt adds shift, cashier, tender, source currency, applied rate and total. A cancellation receipt itemizes the affected traveler, refundable component, retained fee, penalty, approved refund and provider status. A crew manifest is limited to the assigned departure and boarding occurrence.

## Appendix L. Data Migration and Reconciliation Plan

Map legacy station, route revision, departure, seat and passenger references separately. Stage rows and reject ambiguous stop order or duplicate active seat claims. Preserve external payment references and issued ticket provenance. Reconcile future travelers by trip and leg, total advances and refunds by currency, cash balances by station and ticket artifact counts. Freeze legacy sales during cutover. Run a final delta import with stable source keys. Reopen only after finance and operations approve the reconciliation and restore plan.

## Appendix M. Outstanding Stakeholder Decisions and Assumptions

| Decision | Proposed baseline | Owner / status |
| --- | --- | --- |
| Scope and hosting | ICT BMC, Cambodia; direct assigned-seat journeys, web/counter sales, connected boarding, cloud multi-tenant and on-premises | Operator director, pending |
| Commercial rules | Ten-minute hold, operator-defined sales cutoff, refund window, fees, discount eligibility and child fares | Commercial lead, pending |
| Cash and tax | English/Khmer, USD/KHR, Asia/Phnom_Penh. Confirm rounding, taxes, FX source, cash controls, journal mappings and treatment of fees | Finance lead and local adviser, pending |
| Payments | Choose supported Cambodian payment channels, verify webhook security, reconciliation cadence and refund capability | Finance and integration leads, pending |
| Boarding | Confirm allowable identification, accessibility requirements, assistance flags, manual outage procedure and no-show timing | Station and accessibility leads, pending |
| Data governance | Confirm consent, retention, residency, incident procedures and authority over passenger exports | Privacy lead and local adviser, pending |
| Technology | Next.js, TypeScript, Tailwind CSS, shadcn/ui; FastAPI, Pydantic, SQLAlchemy 2; PostgreSQL RLS, Redis, MinIO/S3, Docker Compose, JWT and RBAC | Technical lead, pending |
| Scale and recovery | Validate workload, availability objective, 15-minute recovery point and four-hour recovery time | Operations lead, pending |

## Appendix N. Requirements Coverage Summary and Quality Control Report

### N.1 Coverage Summary (actual counts generated from the registry)

| Item | Count |
| --- | --- |
| Modules | 15 |
| Functional requirements (total) | 128 |
| — Mandatory | 128 |
| — Optional | 0 |
| Business rules | 30 |
| Non-functional requirements | 45 |
| Security requirements | 30 |
| Localization requirements | 4 |
| Database tables | 60 |
| Database columns (table-specific) | 315 |
| API resources | 61 |
| API endpoints | 294 |
| Permission codes | 173 |
| Roles | 12 |
| UI screens | 69 |
| Wireframes | 12 |
| Business workflows | 12 |
| Reports | 15 |
| Acceptance criteria (FR + NFR + SEC) | 203 |
| Given-When-Then test scenarios | 82 |
| Acceptance test cases (AT, one per FR) | 128 |
| Balanced journal examples (all balanced) | 4 |
| Integration requirements | 5 |
| Figures (including wireframes) | 37 |

N.1 Coverage Summary (actual counts generated from the registry)

| Item | Count |
| --- | --- |
| Mandatory FRs with explicit GWT scenarios | 72 |
| Mandatory FRs without a UI screen (backend-only) | 0 |

### N.2 Internal Consistency Checks

The checks below were executed automatically by the document generator before export. "FAIL" items, if any, are listed with detail and are tracked in Appendix M.

| Check | Result | Detail |
| --- | --- | --- |
| All foreign keys reference defined tables | Pass |  |
| No FLOAT/DOUBLE/REAL types in data dictionary | Pass |  |
| Monetary columns use exact NUMERIC types | Pass |  |
| Every document table has defined status transitions (Appendix H) | Pass |  |
| State diagram hold_state uses only statuses defined for holds | Pass |  |
| State diagram ticket_state uses only statuses defined for tickets | Pass |  |
| Resource table exists (61 items) | Pass |  |
| Every API permission code is granted to at least one role in the matrix | Pass |  |
| Business rule IDs unique | Pass | 30 rules |
| All API references in FRs resolve to defined endpoints | Pass | [] |
| All table references in FRs exist in the data dictionary | Pass | [] |
| All business-rule references in FRs exist | Pass | [] |
| FR IDs unique and sequential | Pass |  |
| All mandatory FRs use "The system shall" | Pass |  |
| All 15 modules have functional requirements | Pass |  |
| Every UI screen maps to at least one backend endpoint | Pass |  |
| All test-scenario traces resolve to endpoints or business rules | Pass | [] |
| Workflow WF-01 API references resolve | Pass |  |
| Workflow WF-01 traces to at least one FR | Pass |  |
| Workflow WF-02 API references resolve | Pass |  |
| Workflow WF-02 traces to at least one FR | Pass |  |

N.2 Internal Consistency Checks

| Check | Result | Detail |
| --- | --- | --- |
| Workflow WF-03 API references resolve | Pass |  |
| Workflow WF-03 traces to at least one FR | Pass |  |
| Workflow WF-04 API references resolve | Pass |  |
| Workflow WF-04 traces to at least one FR | Pass |  |
| Workflow WF-05 API references resolve | Pass |  |
| Workflow WF-05 traces to at least one FR | Pass |  |
| Workflow WF-06 API references resolve | Pass |  |
| Workflow WF-06 traces to at least one FR | Pass |  |
| Workflow WF-07 API references resolve | Pass |  |
| Workflow WF-07 traces to at least one FR | Pass |  |
| Workflow WF-08 API references resolve | Pass |  |
| Workflow WF-08 traces to at least one FR | Pass |  |
| Workflow WF-09 API references resolve | Pass |  |
| Workflow WF-09 traces to at least one FR | Pass |  |
| Workflow WF-10 API references resolve | Pass |  |
| Workflow WF-10 traces to at least one FR | Pass |  |
| Workflow WF-11 API references resolve | Pass |  |
| Workflow WF-11 traces to at least one FR | Pass |  |
| Workflow WF-12 API references resolve | Pass |  |
| Workflow WF-12 traces to at least one FR | Pass |  |
| All balanced journal examples are balanced (Σ debit = Σ credit) | Pass | 4 examples checked |
| Every table appears in at least one module ERD | Pass |  |
| All ERD entities are defined tables | Pass |  |
| Every table appears exactly once in Section 10.2 | Pass |  |
| All report source tables are defined | Pass | [] |
| Every mandatory FR has an acceptance criterion | Pass |  |
| Every mandatory FR has an acceptance test case (AT) in the RTM | Pass | 128 AT cases |
| Every business rule is referenced by at least one FR or test | Pass |  |

N.2 Internal Consistency Checks

| Check | Result | Detail |
| --- | --- | --- |
| Every FR ID referenced in the document exists | Pass |  |
| Every API ID referenced in the document exists | Pass |  |
| Every business rule ID referenced in the document exists | Pass |  |
| Every UI screen ID referenced exists | Pass |  |
| Every test scenario ID referenced exists | Pass |  |
| Declared coverage counts equal registry counts | Pass | FR 128, BR 30, tables 60, endpoints 294, screens 69, workflows 12, reports 15, TS 82 |

### N.3 Backend-Only Requirements

These mandatory requirements have no dedicated screen because they are enforced in the backend or by infrastructure; they are verified through API and integration tests: .

## Appendix O. Mermaid Diagram Source

The rendered figures in this document were produced from the Mermaid definitions below. Keep them under version control with the requirement registry and re-render when the specification changes. Wireframes are produced from HTML mock-ups and are not Mermaid diagrams.

### O.context — System context of the Online Bus Reservation System

flowchart TB

N0["Passenger browser"]

N1["Reservation service"]

N2["Counter terminal"]

N3["Crew scanner"]

N4["Payment provider"]

N5["Messaging provider"]

N0 --> N1

N2 --> N1

N3 --> N1

N1 --> N4

N1 --> N5

### O.modules — Module dependency map

flowchart TB

N0["Route and layout"]

N1["Published departure"]

N2["Seat hold"]

N3["Fare quote"]

N4["Reservation"]

N5["Verified tender"]

N6["Ticket"]

N7["Boarding"]

N0 --> N1

N1 --> N2

N3 --> N2

N2 --> N4

N5 --> N4

N4 --> N6

N6 --> N7

### O.erd_core — Conceptual ERD of core entities

erDiagram

operators ||--o{ routes : ""

routes ||--o{ stop_calls : ""

stations ||--o{ stop_calls : ""

operators ||--o{ layouts : ""

layouts ||--o{ seats : ""

routes ||--o{ trips : ""

layouts ||--o{ trips : ""

trips ||--o{ trip_calls : ""

stop_calls ||--o{ trip_calls : ""

trips ||--o{ leg_inventory : ""

seats ||--o{ leg_inventory : ""

holds |o--o{ leg_inventory : ""

booking_items |o--o{ leg_inventory : ""

trips ||--o{ holds : ""

holds ||--o{ bookings : ""

bookings ||--o{ booking_items : ""

seats ||--o{ booking_items : ""

stop_calls ||--o{ booking_items : ""

stop_calls ||--o{ booking_items : ""

trips ||--o{ booking_items : ""

bookings ||--o{ payment_intents : ""

payment_intents ||--o{ settlements : ""

booking_items ||--o{ tickets : ""

### O.erd_02 — ERD — Operator identity and access

erDiagram

operators ||--o{ staff : ""

staff ||--o{ assignments : ""

stations ||--o{ assignments : ""

staff |o--o{ sessions : ""

accounts |o--o{ sessions : ""

operators ||--o{ accounts : ""

### O.erd_03 — ERD — Stations and route patterns

erDiagram

operators ||--o{ routes : ""

routes ||--o{ stop_calls : ""

stations ||--o{ stop_calls : ""

stop_calls ||--o{ distances : ""

stop_calls ||--o{ distances : ""

### O.erd_04 — ERD — Fleet and seat layouts

erDiagram

operators ||--o{ staff : ""

operators ||--o{ layouts : ""

layouts ||--o{ seats : ""

layouts ||--o{ vehicles : ""

trips ||--o{ restrictions : ""

seats ||--o{ restrictions : ""

stop_calls ||--o{ restrictions : ""

stop_calls ||--o{ restrictions : ""

staff |o--o{ restrictions : ""

vehicles ||--o{ trips : ""

layouts ||--o{ trips : ""

### O.erd_05 — ERD — Timetables and departures

erDiagram

routes ||--o{ stop_calls : ""

layouts ||--o{ vehicles : ""

routes ||--o{ calendars : ""

calendars ||--o{ exceptions : ""

routes ||--o{ trips : ""

vehicles ||--o{ trips : ""

calendars ||--o{ trips : ""

layouts ||--o{ trips : ""

trips ||--o{ trip_calls : ""

stop_calls ||--o{ trip_calls : ""

### O.erd_06 — ERD — Fares and quotations

erDiagram

operators ||--o{ routes : ""

routes ||--o{ stop_calls : ""

routes ||--o{ trips : ""

routes ||--o{ fare_rules : ""

stop_calls ||--o{ fare_rules : ""

stop_calls ||--o{ fare_rules : ""

operators ||--o{ fee_rules : ""

trips ||--o{ quotes : ""

stop_calls ||--o{ quotes : ""

stop_calls ||--o{ quotes : ""

### O.erd_07 — ERD — Availability and seat holds

erDiagram

trips ||--o{ quotes : ""

trips ||--o{ leg_inventory : ""

seats ||--o{ leg_inventory : ""

holds |o--o{ leg_inventory : ""

booking_items |o--o{ leg_inventory : ""

trips ||--o{ holds : ""

quotes ||--o{ holds : ""

holds ||--o{ hold_items : ""

seats ||--o{ hold_items : ""

holds |o--o{ inventory_events : ""

trips ||--o{ inventory_events : ""

seats ||--o{ inventory_events : ""

seats ||--o{ booking_items : ""

trips ||--o{ booking_items : ""

### O.erd_08 — ERD — Passenger identity and contact

erDiagram

operators ||--o{ accounts : ""

bookings ||--o{ travelers : ""

bookings ||--o{ contacts : ""

accounts ||--o{ preferences : ""

contacts |o--o{ bookings : ""

### O.erd_09 — ERD — Reservations and sales channels

erDiagram

quotes ||--o{ holds : ""

bookings ||--o{ travelers : ""

bookings ||--o{ contacts : ""

holds ||--o{ bookings : ""

quotes ||--o{ bookings : ""

contacts |o--o{ bookings : ""

policies ||--o{ bookings : ""

bookings ||--o{ booking_items : ""

travelers ||--o{ booking_items : ""

policies ||--o{ booking_items : ""

bookings ||--o{ counter_sales : ""

bookings ||--o{ booking_events : ""

### O.erd_10 — ERD — Payments and reconciliation

erDiagram

bookings ||--o{ payment_intents : ""

payment_intents ||--o{ provider_events : ""

payment_intents ||--o{ settlements : ""

provider_events |o--o{ reconciliation_cases : ""

settlements |o--o{ reconciliation_cases : ""

staff ||--o{ reconciliation_cases : ""

### O.erd_11 — ERD — Ticket issue and verification

erDiagram

booking_items ||--o{ tickets : ""

tickets ||--o{ ticket_tokens : ""

tickets ||--o{ artifacts : ""

tickets ||--o{ delivery_attempts : ""

### O.erd_12 — ERD — Cancellation and exchange

erDiagram

policies ||--o{ booking_items : ""

operators ||--o{ policies : ""

booking_items ||--o{ cancellations : ""

policies ||--o{ cancellations : ""

booking_items ||--o{ exchanges : ""

holds ||--o{ exchanges : ""

cancellations |o--o{ refunds : ""

settlements ||--o{ refunds : ""

### O.erd_13 — ERD — Boarding and manifests

erDiagram

trips ||--o{ manifests : ""

stop_calls ||--o{ manifests : ""

trips ||--o{ device_assignments : ""

staff ||--o{ device_assignments : ""

device_assignments ||--o{ scans : ""

tickets ||--o{ scans : ""

trips ||--o{ scans : ""

stop_calls ||--o{ scans : ""

tickets ||--o{ boarding_events : ""

staff ||--o{ boarding_events : ""

### O.erd_14 — ERD — Disruptions and vehicle changes

erDiagram

vehicles ||--o{ trips : ""

trips ||--o{ booking_items : ""

trips ||--o{ incidents : ""

trips ||--o{ swaps : ""

vehicles ||--o{ swaps : ""

vehicles ||--o{ swaps : ""

booking_items ||--o{ reaccommodations : ""

incidents ||--o{ reaccommodations : ""

trips |o--o{ reaccommodations : ""

booking_items |o--o{ reaccommodations : ""

incidents ||--o{ notices : ""

### O.erd_15 — ERD — Cash shifts and accounting export

erDiagram

stations ||--o{ shifts : ""

staff ||--o{ shifts : ""

shifts ||--o{ cash_movements : ""

bookings |o--o{ cash_movements : ""

shifts ||--o{ closings : ""

staff |o--o{ closings : ""

settlements |o--o{ journal_exports : ""

### O.erd_16 — ERD — Audit, reporting and service messages

erDiagram

operators ||--o{ staff : ""

staff ||--o{ report_runs : ""

bookings |o--o{ messages : ""

operators ||--o{ imports : ""

### O.three_tier — Three-tier architecture with modular monolith backend

flowchart TB

N0["Web and scanner"]

N1["API services"]

N2["PostgreSQL"]

N3["Object storage"]

N4["Outbox worker"]

N5["Provider adapters"]

N0 --> N1

N1 --> N2

N1 --> N3

N2 --> N4

N4 --> N5

### O.deploy — Docker deployment architecture

flowchart TB

N0["TLS ingress"]

N1["Web container"]

N2["API container"]

N3["Private data network"]

N4["Worker container"]

N5["Encrypted backup"]

N0 --> N1

N1 --> N2

N2 --> N3

N4 --> N3

N3 --> N5

### O.auth — Authentication and token sequence

flowchart TB

N0["Account or guest challenge"]

N1["Scoped session"]

N2["Authorize resource"]

N3["Own booking"]

N4["Assigned station or trip"]

N0 --> N1

N1 --> N2

N2 --> N3

N2 --> N4

### O.posting — Settlement decision

flowchart TB

N0["Verified capture"]

N1["Lock booking and allocations"]

N2["Hold valid"]

N3["Hold expired"]

N4["Confirm and enqueue tickets"]

N5["Record unapplied receipt"]

N0 --> N1

N1 --> N2

N1 --> N3

N2 --> N4

N3 --> N5

### O.nav — Application navigation map (top-level sidebar groups)

flowchart LR

APP["OBRS"]

APP --> N0["Operator identity and access > Operators"]

APP --> N1["Operator identity and access > Staff"]

APP --> N2["Operator identity and access > Assignments"]

APP --> N3["Operator identity and access > Sessions"]

APP --> N4["Stations and route patterns > Stations"]

APP --> N5["Stations and route patterns > Routes"]

APP --> N6["Stations and route patterns > Stop calls"]

APP --> N7["Stations and route patterns > Distances"]

APP --> N8["Fleet and seat layouts > Layouts"]

APP --> N9["Fleet and seat layouts > Seats"]

APP --> N10["Fleet and seat layouts > Vehicles"]

APP --> N11["Fleet and seat layouts > Restrictions"]

APP --> N12["Timetables and departures > Calendars"]

APP --> N13["Timetables and departures > Exceptions"]

APP --> N14["Timetables and departures > Trips"]

APP --> N15["Timetables and departures > Trip calls"]

APP --> N16["Fares and quotations > Fare rules"]

APP --> N17["Fares and quotations > Promotions"]

APP --> N18["Fares and quotations > Fee rules"]

APP --> N19["Fares and quotations > Quotes"]

APP --> N20["Availability and seat holds > Leg inventory"]

APP --> N21["Availability and seat holds > Holds"]

APP --> N22["Availability and seat holds > Hold items"]

APP --> N23["Availability and seat holds > Inventory events"]

APP --> N24["Passenger identity and contact > Accounts"]

APP --> N25["Passenger identity and contact > Travelers"]

APP --> N26["Passenger identity and contact > Contacts"]

APP --> N27["Passenger identity and contact > Preferences"]

APP --> N28["Reservations and sales channels > Bookings"]

APP --> N29["Reservations and sales channels > Booking items"]

APP --> N30["Reservations and sales channels > Counter sales"]

APP --> N31["Reservations and sales channels > Booking events"]

APP --> N32["Payments and reconciliation > Payment intents"]

APP --> N33["Payments and reconciliation > Provider events"]

APP --> N34["Payments and reconciliation > Settlements"]

APP --> N35["Payments and reconciliation > Reconciliation cases"]

APP --> N36["Ticket issue and verification > Tickets"]

APP --> N37["Ticket issue and verification > Ticket tokens"]

APP --> N38["Ticket issue and verification > Artifacts"]

APP --> N39["Ticket issue and verification > Delivery attempts"]

APP --> N40["Cancellation and exchange > Policies"]

APP --> N41["Cancellation and exchange > Cancellations"]

APP --> N42["Cancellation and exchange > Exchanges"]

APP --> N43["Cancellation and exchange > Refunds"]

APP --> N44["Boarding and manifests > Manifests"]

APP --> N45["Boarding and manifests > Device assignments"]

APP --> N46["Boarding and manifests > Scans"]

APP --> N47["Boarding and manifests > Boarding events"]

APP --> N48["Disruptions and vehicle changes > Incidents"]

APP --> N49["Disruptions and vehicle changes > Swaps"]

APP --> N50["Disruptions and vehicle changes > Reaccommodations"]

APP --> N51["Disruptions and vehicle changes > Notices"]

APP --> N52["Cash shifts and accounting export > Shifts"]

APP --> N53["Cash shifts and accounting export > Cash movements"]

APP --> N54["Cash shifts and accounting export > Closings"]

APP --> N55["Cash shifts and accounting export > Journal exports"]

APP --> N56["Audit, reporting and service messages > Audit events"]

APP --> N57["Audit, reporting and service messages > Report runs"]

APP --> N58["Audit, reporting and service messages > Messages"]

APP --> N59["Audit, reporting and service messages > Imports"]

APP --> N60["Passenger travel > Find a bus"]

APP --> N61["Passenger travel > Choose seats"]

APP --> N62["Passenger travel > Fare review"]

APP --> N63["Passenger travel > Checkout"]

APP --> N64["Passenger travel > Manage booking"]

APP --> N65["Passenger travel > Change a trip"]

APP --> N66["Passenger travel > Passenger profile"]

APP --> N67["Passenger travel > Mobile ticket"]

### O.hold_state — Holds lifecycle

stateDiagram-v2

active --> consumed

active --> expired

active --> released

### O.ticket_state — Tickets lifecycle

stateDiagram-v2

issued --> boarded

issued --> superseded

issued --> void
