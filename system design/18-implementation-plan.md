# Implementation order, migration and release checks

[System review](13-hospital-review.md) · [Architecture](14-care-platform.md) · [Queue and TV](15-queues-and-displays.md) · [Consultations](16-specialty-encounters.md) · [Hospital workflows](17-hospital-workflows.md)

**Status · Phases 1–8 implemented locally.** See [Team and services](../ORGANISATION.md#phase-1--team-and-services) and [Parallel outpatient care](../ORGANISATION.md#phase-2--parallel-outpatient-care) for setup, opt-in and recovery. The local pilot uses the existing board, command, care and portal routes with versioned duties and encounter endpoints. Focused SQLite checks cover calendar exchanges, parallel occupancy, private notes, activation and equipment conflicts. [Phase 3](../ORGANISATION.md#phase-3--waiting-room-and-patient-queue) adds paired displays and the patient queue. Critical local checks cover the B17 workflow, room filtering, pairing expiry, revocation, timed blanking and page rotation. [Phase 4](../ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake) covers general medicine, dentistry, vitals, referral, review and signing. The local pilot uses scoped encounter action commands for versioned save, sign, correction and release. [Phase 5](../ORGANISATION.md#phase-5--diagnostics-and-billing) covers diagnostic orders, verification and corrections, result review, source-linked charges, invoices, deposits, refunds and till shifts. [Phase 6](../ORGANISATION.md#phase-6--inpatient-foundation) adds the local-only ward simulation. H10 SQLite checks cover concurrent allocation attempts, a full ward, opposing transfers, expiry, cancellation, cleaning, shift acceptance, interval pricing and duplicate retries. [Phase 7](../ORGANISATION.md#phase-7--inpatient-continuity) covers inpatient care, pharmacy, discharge and settlement in the fictional clinic. H11 and H12 use synthetic SQLite stays. [Phase 8](19-partner-modules.md) adds ten independently pausable services in the local simulation. H15–H18 exercise synthetic cases. Production migration, Firestore concurrency, delivery validation, real integrations, training and partner acceptance remain pending. Each phase ends with a working demonstration, tests, updated operator notes, feature switch and rollback procedure.

## Roadmap and demonstrations

| Phase | Deliverable | Demonstration required to advance |
|---|---|---|
| 0 · Baseline | Capture existing solo workflow, scope fixtures, per-command storage counters and migration dry run | Reproduce a walk-in through signed document, receipt, portal release and day close. Confirm a second isolated tenant cannot see it. |
| 1 · People and facilities | Facility settings, practitioner directory, departments, service definitions, rooms, capabilities and named assignments | Configure a dentist and physician with separate rooms. Disable one assignment without losing signed history. The solo workflow still has no new required clicks. |
| 2 · Parallel outpatient core | Provider calendars, resource locks, patient booking, independent lanes, encounter-owned drafts, targeted alerts | Start two simultaneous visits in different rooms. A competing claim on either room fails cleanly. Booking another non-overlapping service works. Keep new non-dental signing off until phase 4. |
| 3 · Waiting-room display | Paired `/display`, private PHR queue status, receipt slip, recall, stale screen and revocation | Run the [B17 example](15-queues-and-displays.md) on TV, phone and desk. Inspect the exact response, DOM, browser storage and logs for leaks. |
| 4 · Dynamic outpatient care | General medicine and dental forms, nursing intake, observations, review, print, referral, prescription and specialty-aware voice | A nurse records vitals for a physician. A dentist signs a separate chart. A template change cannot alter earlier documents. Manual workflow works with AI unavailable. |
| 5 · Diagnostics and revenue | Structured orders, results worklist, acknowledgement, tariff versions, itemised charges, deposits and shift closing | Perform a consult, lab test and scan, correct one report, release it and reconcile the [sample ledger](17-hospital-workflows.md). No duplicate charge. |
| 6 · Inpatient foundation | Admission requests, ward census, bed allocation, transfers, accountable teams, occupancy ledger | Simulate a full ward, simultaneous allocation, cancelled hold, transfer, cleaning and change of shift. Keep inpatient use synthetic. |
| 7 · Inpatient continuity | Nursing tasks, medication orders, pharmacy, stock, administration history, rounds, discharge summary, follow-up and final bill | Rehearse a complete multi-day stay through departure, a delayed corrected report and financial settlement. Open one staffed ward only after the release checks below. |
| 8 · Expansion by partner need | Additional reviewed specialties, referral networks, emergency, theatre, specialist units, claims, device and exchange adapters | Each module gets its own scope, clinical and operational owner, training, integration tests and recovery exercise. No blanket hospital readiness claim. |

Phases 1–4 constitute the first multispecialty outpatient pilot. Phase 3 can run against a single pilot lane once the v2 queue contract is stable. No hospital should depend on the ward module during phase 6.

## First implementation ticket · facility and clinician directory

**Goal.** One organisation can configure a solo practice or a facility with two clinicians, two services and two rooms. The initial change records who is eligible to provide a service. It leaves booking, queue and signing behaviour unchanged until those consumers migrate.

1. **Characterise existing behaviour.** Add fixtures for default and scoped clinics, Dentist, Reception, owner and revoked sessions, old appointments with free-text dentist labels, a pending draft and a signed prescription. Capture API response fields and receipts before changing anything.
2. **Create typed contracts.** Add `backend/facilities/` for facility, department, room, practitioner, specialty, service and dated assignment models. Reuse the scoped store and Batch. Validate tenant-local references, display labels, overlapping room definitions, service eligibility and effective dates. Use stable IDs, not phone-derived practitioner IDs. Keep an explicit legacy dentist mapping.
3. **Introduce capabilities.** Add `backend/auth/permissions.py` with a server-side scoped decision function and role matrix tests. Wire existing account lookup and admin invitations to assignment resolution. Do not treat a new role string as a dentist. Audit every grant. Keep clinical grants off for newly configured services until phase 4.
4. **Add an admin slice.** Register `GET /api/v2/directory` with role-specific fields and paginated results. Add typed commands for the scoped facility administrator to create or update services, resources and assignments. The platform console can provision an administrator. Do not expose clinical cases or login secrets in either directory. Include activation, expiry, leave, disable and conflict handling.
5. **Create mobile setup.** In `frontend/src/facilities/` build Settings → Team and services using the shared shell. Reuse staff invitation, show current assignments, unassigned services and retirement warnings. Solo setup preselects the existing clinic, dentistry and room. Multi-site choices stay within membership. Avoid new onboarding checks during a visit.
6. **Deliver a dry-run tool.** From sanitised fixtures, report existing staff, unique mappings, proposed defaults and unresolved labels by opaque reference. Output no patient data. Require explicit operator resolution of ambiguities. Repeating the job must create no duplicate practitioner, room or service.

**Definition of done.** A second doctor can be configured, deactivated and reactivated without changing patient data. A receptionist cannot grant privileges. An owner cannot read charts via setup. Tenant B identifiers fail in tenant A. Disabled assignments disappear on refresh and fail immediately on the server. Legacy solo fixtures and all earlier tests pass. No background writes to the live database.

## Migration and rollback

Use a per-tenant version registry, not one environment switch for every clinic. Suggested capabilities include `directoryV2`, `outpatientV2`, `queueDisplay`, `specialtyForms`, `ordersV2`, `revenueV2` and `inpatient`. Validate dependencies server-side. A hidden button alone cannot disable an API.

| Existing data | Forward mapping and protection |
|---|---|
| Clinic namespace, directory and `live.subscription` | Keep namespace and staff sessions scoped. Create one default facility, settings, entitlement reference and local timezone. Reconcile policy before moving writers. |
| Dentist and Reception accounts | Preserve account IDs, MFA and revocation behaviour. Map legacy duties explicitly. Match clinician registrations to named practitioners with operator review. Never grant every clinician finance or admin privileges. |
| Day appointments, online slots, patient appointment copies | Stable booking IDs and patient references. Resolve free-text labels through a reviewed mapping. Quarantine ambiguous assignments and clashes for manual resolution. Compare appointment counts, time, status, history and published capacity. |
| Active queue, Called, pending escalation, prior-day tickets | Drain active lanes where possible. Otherwise import verified status, original tokens, timestamps and counter high-water mark. Reconcile unacknowledged work. Ensure one active claim per resource. |
| Patient draft, signed visits, teeth, presets and treatment progress | Map draft owner and entry to a single encounter, isolate orphan drafts for review. Preserve original documents, identifiers, author, release state, historic FDI data and plan amounts. Do not sign or bill history. |
| Tests and requested uploads | Retain historical names and report links. Do not infer a performed order. Review outstanding requests and preserve access scopes. |
| Daily ledger and outstanding balances | Keep closed documents read-only. Carry reconciled open balances with source links and a cutover date. Never replay historical charges as new income. Reconcile in paise per patient, account and business day. |
| Doctor push devices and scheduled jobs | Map verified account bindings only. Retire broadcast targets at cutover. Rebuild future reminders once and recheck permissions before delivery. |

**Cutover sequence**

1. Inventory documents, sizes, unassigned clinicians, current work and incompatible clients. Use a synthetic rehearsal and a restricted recovery copy under the facility’s data policy. Estimate backup costs and confirm restoration before writing production data.
2. Add compatible readers first. Generate deterministic v2 IDs per source and tenant. Stage in small resumable batches with checkpoints, source versions and reconciliation counts. No duplicate notifications, charges or irreversible edits. Avoid a production clone in another Firebase project.
3. Shadow-read and compare new indexes to the old system. Schedule a short tenant-specific write pause with an agreed downtime workflow. Drain or capture deltas, check invariants and update a writer epoch transactionally. Reject stale old clients and require reload. Have exactly one authoritative write path.
4. Enable one tenant and verify sign-in, assignment, queue, saved drafts, document rendering, reminders, finance and portal permissions. Expand only after reviewing errors, cost and staff feedback.
5. Before v2 writes, revert the epoch and readers if checks fail. After incompatible writes, pause affected commands, keep verified read access, use a compatible build or forward repair, and reconcile post-cutover events. Never point an old single-chair writer at new multi-doctor activity. Keep old records under the agreed retention policy.

## Verification matrix

| ID | Exercise and expected invariant |
|---|---|
| H01 | Change tenant, facility, patient, practitioner, attachment and account IDs in every endpoint family. Reject without disclosing records or changing totals. Revoke access during a session. |
| H02 | Race two portal reservations and a desk booking for one slot. Exactly one wins. Two doctors in different rooms can overlap. The same doctor at another site cannot. A failed move preserves the first reservation. |
| H03 | Repeat arrival after a timeout. Allocate one token. Race starts across rooms and lanes for the same clinician or patient. Only one exclusive claim survives. Test return, defer, escalation and midnight. |
| H04 | B17 has the same rank on desk and portal. TV has token-only JSON. Test another tenant’s code, expired pairing, screen revocation, stale timer, reconnect, long queues and no repeated chime. |
| H05 | Two clinicians open the same chart for different authorised encounters. Draft A cannot overwrite or sign B. Resolve a conflicting allergy update. Sign twice with the same key and issue once. |
| H06 | Review old dental history after enabling general medicine. Switch layout and template revisions. Reject unsupported specialty fields, wrong-side values, stale AI suggestions and AI without permission. |
| H07 | Test repeated and corrected observations, wrong patient, missing units, nurse permissions, unacknowledged escalation, referral acceptance and coverage expiry. |
| H08 | Reject a specimen or cancel a request. Correct a final report after clinician departure. A named covering team sees the task. An unsolicited patient upload fails. |
| H09 | Replay service events under new request IDs, partial settlement, credits, refunds, close-day races and transfer-day charges. Totals match source events exactly. |
| H10 | Race two admissions on one bed, two beds for one patient and opposing transfers. Verify one active claim, no gaps or overlaps, no double rent and no allocation to a bed awaiting cleaning. |
| H11 | Shift changes during a medication order update. Superseded tasks cannot be completed. A held, omitted or refused dose never becomes an administered dose. Stock and returns reconcile. |
| H12 | Departure with an unpaid balance and pending test. Discharge summary remains accessible after authorised release, bed awaits cleaning, outstanding account stays open and review responsibility persists. |
| H13 | Interrupt migration and re-run. Reconcile every source and restore a backup in isolation. A stale installed PWA cannot write old formats. Old clinic URLs still work. |
| H14 | Simulate Firestore contention, lost network, failed worker, offline display, clock rollover and delayed FCM. Verify safe fallback, idempotent replay and no patient data in caches or notifications. |
| H15 | Temporary emergency identity, triage, restricted reception view, handover, intake pause, admission request, overlapping theatre bookings, recovery and cleaning. |
| H16 | Specialist unit locks, maternity bands, blood traceability and exactly one filed observation after a retry. |
| H17 | Specialist privacy and summary release, referral ownership, exchange source and chart matching, acknowledgement and import. |
| H18 | Split invoice responsibility, denial, appeal and replay of a reconciled remittance without double collection. |

Run Python unit/API tests and React build/tests on each slice. Use SQLite for deterministic fixtures, the Firestore emulator for key/query parity and parallel transactions, and browser tests on phone, desktop and TV. SQLite's serial writer cannot validate Firestore contention. Use synthetic load in an approved environment before any hospital rollout.

### Operational gates

- **Quantify load.** Start with a proposed two-doctor exercise, two receptionists, one nurse, two displays and ten simultaneous portal clients. Repeat at the partner's peak workload plus headroom. Record p50/p95, cold starts, retry conflicts, document sizes and cost per visit. Pilot targets are warm p95 under two seconds for start and booking, visible TV change within 20 seconds on a healthy network and blank by 60 seconds without updates. These are test goals, not measured service levels. Reassess current Cloud Run concurrency and instance limits before wards.
- **Keep KPIs on demand.** User selects scope, report and date range, then Fetch. Cache only authorised results in session memory with filter and **Last updated**. Clear on permission or tenant change. Track wait by service, no-shows, volume, room use, test turnaround, pending reviews, net collections, outstanding bills, staffed-bed occupancy, length of stay and pending discharges. Report denominators, date basis, missing events and projection lag.
- **Rehearse outages.** Agree a named owner, recovery time and acceptable data loss for each module. Verify restore and event replay. Practise numbered paper intake, wristband reconciliation, ward lists, medication records, critical-result calls and two-person reconciliation of duplicate risks after recovery. Test continuity without Groq, FCM, TV and internet.
- **Obtain partner review.** Clinical leads validate forms, credentials, handoffs, local escalation rules and discharge documents. Finance validates taxes, rounding, deposits, tariffs and reversals. Privacy and security leads review grants, minors, consent, AI processing, logging, retention, incident handling, screen placement and exports. Review the applicable Indian requirements and [MeitY enforcement timeline](https://www.meity.gov.in/documents/act-and-policies/enforcement-timeline-for-the-dpdp-act-2025-gDOxUjMtQWa) with qualified local advisers. No compliance or certification claim is implied.
- **Stop expansion** on any wrong-patient action, cross-tenant disclosure, lost alert, duplicate monetary posting, double occupancy or failed restore. Contain the problem, preserve evidence, reconcile and repeat the affected exercises before resuming.
