# AsyncClinic EHR & PHR | System design

## Current expansion plan

[Hospital scenarios](35-hospital-scenarios.md) covers scan appointments, transfers between hospitals, diagnoses, order sets, health packages, disease reports, implants, ward infections, meals, police cases, incidents, feedback and private notes, and lists what is not built yet. [Outpatient pharmacy](36-pharmacy.md) covers counter sales, stock, purchasing, returns and registers. [Housekeeping](37-housekeeping.md) covers cleaning rounds, requests, beds, linen, laundry and medical waste. [Staff rosters](39-staff-rosters.md) covers weekly duties, leave, swaps, cover and attendance. [One person, several jobs](38-one-person-several-jobs.md) covers the manager account, a doctor who runs a small clinic, and extra work.

[Support, invoices and leaving clinics](34-commercial.md) covers help requests, trial notices, printable invoices and the readable export for a clinic that leaves.

[Cost, speed and capacity](33-capacity.md) records what one clinic uses, how many the service can handle and what to change first.

[Security, account recovery and data retention](32-security.md) covers the access tests, owner recovery, incident steps and what the app keeps.

[15.5 release and recovery](31-stabilisation.md) covers the owner operations register, offline backup procedure, release verification and rollback.

[Phase 15 clinical quality](30-clinical-quality.md) covers lead access, version history, clinician corrections, de-identified evaluation and on-demand reporting by language.

[Phase 14 partner interoperability](29-interoperability.md) covers facility-specific connections, lab verification, summary acknowledgements, corrections, retries and reconciliation.

[Phase 13 partner pilot review](28-pilot.md) covers operational and cost evidence, trial pricing, permissioned case studies and lab exchange rehearsal.

[Phase 12 service reconciliation and onboarding](27-reconciliation.md) covers charge exceptions, review before closing, migration rehearsals, setup timing and restore controls.

[Phase 11 visit summaries and follow-up](26-visit-summary.md) covers English and Hindi patient views, clinical review templates, longitudinal care plans and routed follow-ups.

[Phase 10 registration and onboarding](25-registration.md) covers returning patients, family profiles, card lookup, duplicate review, migration and downtime reconciliation.

[Phase 9 workflow implementation](24-workflow.md) covers assignment, clinical follow-up, shift exceptions, escalation and recovery.

Start with the [product review and next 90 days](23-product-review.md) for the latest findings, evidence and release priorities.

The [clinic feature controls](22-clinic-feature-controls.md) cover versioned packages, site exclusions, access checks and safe downgrades.

See the [product roadmap](21-product-roadmap.md) for the next pilot, outcome measures and longer-term priorities.

For the current rollout status and measured read budget, see the [eight-phase production review](20-production-review.md).

Start with the [system review](13-hospital-review.md) and [phased implementation plan](18-implementation-plan.md). Phase 1 adds the [facility and practitioner directory](../ORGANISATION.md#phase-1--team-and-services). [Phase 2](../ORGANISATION.md#phase-2--parallel-outpatient-care) enables parallel bookings, independent queues and private encounter drafts per clinic. [Phase 3](../ORGANISATION.md#phase-3--waiting-room-and-patient-queue) adds paired displays, patient queue status, recall and printable slips. [Phase 4](../ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake) adds nursing intake, versioned consultations, prescriptions and referrals. [Phase 5](../ORGANISATION.md#phase-5--diagnostics-and-billing) adds diagnostic results, accounts, payments and shift closing. [Phase 6](../ORGANISATION.md#phase-6--inpatient-foundation) simulates admissions, ward occupancy, transfers and handovers with fictional patients. [Phase 7](../ORGANISATION.md#phase-7--inpatient-continuity) extends the same simulation through bedside care, dispensing, clinical discharge, patient follow-up and financial settlement.

| Decision | Design |
|---|---|
| How do we support multiple facilities, clinicians and roles on the current stack? | [Care platform architecture](14-care-platform.md) |
| How does each patient know who is being seen and how many people are ahead? | [Scheduling, patient queue and waiting-room TV](15-queues-and-displays.md) |
| How does the consultation change by specialty and include nurse-recorded vitals? | [Dynamic encounters](16-specialty-encounters.md) |
| How do we connect consultations, tests, billing, beds, medicines and discharge? | [Hospital workflows](17-hospital-workflows.md) |
| How do we rehearse each partner service and recover from failures? | [Phase 8 partner modules](19-partner-modules.md) |

**[Preview the waiting-room TV and patient queue together](queue-study.html)**. Open the file locally in a browser and select a scenario. It uses fictional tokens and makes no network requests.

## Original outpatient pilot

**Recommendation** • Build a subscription service for independent clinics and hospital groups. Start with the full outpatient dental visit at one branch, then validate across two unrelated subscribers before expansion. Use one transactional backend, a responsive clinic workspace and a separate patient portal. Keep frequent lookups on the device and commit consequential actions centrally.

The first product test is whether a receptionist, dentist, cashier and patient can complete this story without entering the same information twice.

> A walk-in gives a name and phone. Reception finds two family members and issues token A17 without guessing. After identity confirmation the dentist starts the visit, marks two teeth, proposes a phased plan and issues a prescription using saved medicines. The patient accepts one phase, pays part of the invoice and gets a receipt. Staff move the follow-up. The doctor sees the new time, the patient sees only released records and the manager sees exactly what was collected today.

## Start here

| Decision or question | Document |
|---|---|
| What should we test with the first clinic to improve adoption? | [Clinic usability and pilot](12-clinic-usability.md) |
| How are the shared React interface and navigation organized? | [Clinic interface](11-interface.md) |
| What do major systems offer and what belongs in the first release? | [Product comparison and scope](01-product.md) |
| Who controls the organization, branches, subscriptions and family access? | [Ownership, access and PHR](02-access-phr.md) |
| Who goes next, who is in the chair and who needs a reminder? | [Clinic day](03-clinic-day.md) |
| How does a tooth become a plan, and how does a prescription become final? | [Clinical design](04-clinical.md) and [interactive tooth selection study](tooth-chart.html) |
| How do prices, estimates, payments and daily totals reconcile? | [Billing and documents](05-billing.md) |
| Where do calls, storage and background jobs go? | [Architecture and performance](06-architecture.md) |
| Which records, constraints, transactions and API responses are needed? | [Data model](07-data.md) and [API contracts](08-api.md) |
| What has to be safe before real patients use it? | [Safety, privacy and operations](09-operations.md) |
| How do we prove the design and decide what ships? | [Delivery plan and tests](10-delivery.md) |
| What should a developer or future assistant preserve? | [Engineering reference](REFERENCE.md) |

## Key choices

- **Your organization** provisions subscribers, plans and software. Each subscriber controls its staff, clinical data and releases. One tenant is one authorized record-sharing boundary. A hospital group may need several.
- **The EHR** is the care team's source for documented visits, medications, dental history and financial records. **The PHR** is the person's own view of released information plus their own entries, sharing controls and requests. Both use the same authorized source for published documents.
- **The clinic screen** opens on Today. Doctor and front desk share a live operational view. Dentist tools sit inside the encounter. A patient can visit without an account, a smartphone or a scheduled slot.
- **The performance rule** is zero remote searches per medicine keystroke. Reuse a versioned catalogue and static assets. Check current identity, permissions, conflicts, medication status and amounts when committing changes.
- **The financial headline** is net collections today. Show invoiced value, outstanding balances, subscription revenue and profit separately. The first release does not calculate profit.

## Working assumptions

Outpatient, permanent dentition, online shared writes, self-pay, one settlement currency per tenant, one timezone per branch, web/tablet first. These are design defaults. Country, prescribing authority, required signatures, tax rules, consent, age thresholds, storage region, retention, expected traffic and operating budget are open. See [release decisions](10-delivery.md#decisions-before-a-real-pilot). A printed prescription, an electronic order sent to a pharmacy and a legally recognized signature have different acceptance criteria.

This folder contains design specifications and a local interaction study using synthetic data. No hosted service, licensed medicine dataset, clinical validation or production benchmark is implied.
