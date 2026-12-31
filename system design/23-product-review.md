# AsyncEHR product review and next 90 days

**Decision for release `b653d99`** · Ship reliable ownership of patient requests and follow-up next. Start with independent Indian outpatient teams with two to ten clinicians, a shared front desk and at least one diagnostic partner. Use their busiest shift as the product test. Keep inpatient and partner services in supervised rehearsal until each receives site acceptance.

The product already covers registration through discharge in software. The strongest sales demonstration would follow one returning patient through two clinicians, a corrected report, a staff change and a clear next step on their phone. Ask the clinic manager to find everything still unresolved at closing time. That final question exposes the most important gaps.

## What the evidence supports

Reviewed the [eight-phase plan](18-implementation-plan.md), [release boundaries](20-production-review.md), [original roadmap](21-product-roadmap.md), [commercial controls](22-clinic-feature-controls.md), React workspaces, FastAPI actions, indexes, notification worker, deployment and recovery documentation. The current local run passed 98 backend tests and 16 frontend tests. A disposable Firestore emulator ran the two-room load scenario. Two additional synthetic probes exercised worklist pagination and notification routing. These are engineering checks. This review did not access live charts, send notifications, audit production settings, exercise every browser flow or establish site readiness. No usage, retention or clinical outcome data was available for this review.

| Area | Already implemented | Next proof or gap |
|---|---|---|
| 1 · Organisation | Tenant workspaces, roles, facilities, staff, rooms, dated assignments | Rehearse onboarding from a real clinic's file layout using fictional rows. Preview duplicates, unresolved matches, rejected rows, access and rollback. |
| 2 · Outpatient | Bookings, published slots, walk-ins, individual queues, chart matching, visit start | Time repeat check-in. Add a review path for changed names, shared numbers and duplicate charts. Never silently merge records. |
| 3 · Live queues | Private patient position, paired TV, stale screen handling and reduced polling | Measure simultaneous independent sessions and a second facility. Rehearse lost internet, TV sleep, ticket fallback and reconciliation. |
| 4 · Clinical | Intake, versioned forms, signed records, cross-doctor history, referrals, AI assistance | Close the inbox gap below. General medicine and dental have built-in outpatient packs. Other enabled generic forms have more limited fields and no voice option. Care-plan templates remain dentist-specific. Validate a second non-dental workflow with a partner. See [forms](../backend/clinical/forms.py) and [feature registry](../backend/features/policy.py). |
| 5 · Diagnostics and finance | Orders, verification, amendments, handover, release, account entries and till controls | Keep unresolved work visible across pages and shifts. Reconcile each source to its financial disposition independently of a balanced till. |
| 6 · Wards | Admission, bed allocation, transfers, clinical coverage and handover | Pilot one primary site and one ward. Verify physical census, duplicate admission handling, downtime logs and midnight charges before extending coverage. |
| 7 · Care and discharge | Medication schedules, dispensing, administration, discharge and settlement | Establish which local regimens fit the supported whole-unit, single-batch workflow. Test unresolved late reports after discharge and pharmacy returns. Keep unsupported workflows out of clinical use. |
| 8 · Partner services | Controlled specialty, acute, exchange, device and payer workflows | Manual events and validated message formats do not demonstrate connected laboratories, PACS, devices or claims processing. Prove one real interface end to end. See [partner boundaries](19-partner-modules.md). |
| Patient and family | Booking, requests, grants, revocation, released records, requested uploads, balances and treatment progress | One next-step view in English and a partner-selected language, print fallback and shared-phone usability trials. Test each scope and immediate revocation. |
| Commercial operations | Packages, restrictions, trial and renewal states, overrides, preview, history, limits and rollback | Complete repeatable onboarding, renewal worklist, costs per tenant and adoption measures. An unknown impact count needs reconciliation. Rehearse downgrades with open work before automating changes. |

## First release backlog

### 1. Route every patient request to someone who can act

**Finding** · The [portal](../frontend/src/portal/Patient.jsx) offers reschedule, cancellation, refill and other requests. The [request handler](../backend/clinical/service.py) writes to the [shared inbox](../backend/clinical/tasks.py) and sends the generic doctor notification. In the [worklist](../backend/actions/dashboard.py) and [workspace](../frontend/src/clinical/Workspace.jsx), clinic inbox and delivery-failure handling are dentist-specific. The [notification matcher](../backend/notifications/reminders.py) matched zero devices for the generic target with a fictional Doctor device, and one for that clinician's individual target. A non-dental practice can receive a request without a clear responder. This finding concerns clinic requests, separate from individually addressed diagnostic alerts.

**Build** · Assign scheduling to the relevant reception team, financial queries to authorised finance staff, and clinical requests to the responsible clinician or an authorised covering team. Ask for a service when ambiguous. Route unresolved ownership to a staffed exception list with minimal context. Show the patient receipt, status, last response and next step. Distinguish acknowledgement from actual fulfilment. Keep clinical content out of administrative lists and notifications. Do not expose the full legacy inbox to every role.

**Acceptance** · At a clinic with no dentist, create each supported request as a patient and as a scoped family delegate. Verify only eligible staff can open it. Disable the assignee, change shift, retry the reply and simulate failed push. Every open request remains findable with one accountable team, and a replay produces a single response. A cancellation request alone cannot cancel the booking.

### 2. Keep time-sensitive follow-up visible until closure

**Reproduced** · In a synthetic [diagnostic index](../backend/operations/diagnostics.py), create an urgent result for clinician A followed by 32 orders belonging to B. The [first page](../backend/actions/projections.py) correctly pins A's pending review. Record further action due today and mark the report released. A's first page now has zero rows. The older page contains **Complete follow-up**. The task survives, but the critical index drops it when review becomes “Action recorded”. Ordinary reviews can also have an empty review deadline. A scheduled scan time is a different event from the deadline for reviewing the result.

**Build** · Keep separate review, follow-up and patient-contact obligations per source version. Let the facility clinical lead set required times and escalation cover. Preserve the original due time after reassignment. Show overdue, due this shift, awaiting acceptance and missing-owner items independently of chronological order pages. A correction opens a fresh review and requires an explicit decision on outstanding prior work. A push receipt, handover offer or report release cannot close the underlying obligation.

**Implementation** · Update a compact facility and assignee due index in the same transaction as the source change. Key by source, version and obligation. Keep text in the authorised source. Page by deadline with a stable tie-breaker. Recheck current permissions, source revision and ownership on every mutation. Reconcile old records in bounded resumable batches before cutover. Surface any backlog or incomplete reconciliation. Do not show “all clear” when coverage is partial. Use the existing worker for bounded due checks with retry and a visible failure queue. Agree an escalation procedure for downtime.

**Acceptance** · Repeat with 33 and 97 orders, expired cover, corrections, a disabled account, rejected transfer, stale tabs and no push token. Every due item appears exactly once in the appropriate queue. Closed items leave it and retain their history. Check that protected items never appear for another tenant. Compare source and index counts at shift end. Use [SAFER follow-up guidance](https://healthit.gov/clinical-quality-and-safety/safer-guides/using-health-it/) as a review aid alongside local clinical approval.

### 3. Make AI context explicit

The [chart review](../backend/clinical/chart_review.py) selects visits, prescriptions and addenda plus profile data, intake, findings and report notes. It does not automatically ingest every verified result, discharge document or attachment that a doctor may see. It falls back to manual review above 60 selected documents or 40,000 encoded bytes. The [voice endpoint](../backend/api/voice.py) also applies separate daily limits of 30 dictations and 30 reviews per clinic alongside commercial limits.

Show the doctor which records were considered, dates, omissions and the reason for any fallback. Keep manual entry available. Apply the same visibility checks as [clinical history](../backend/api/history.py), current processing permission and correction status before adding any new source. Link suggestions to relevant evidence and retain clinician-controlled addition. Validate omissions, unsupported additions, wrong attribution, language and correction burden with authorised evaluation cases. Avoid promises of whole-chart analysis or improved outcomes without evidence.

## Proposed sequence and exit criteria

These are proposed targets, subject to pilot feedback. The owner of each decision should record sample size, exclusions, baseline and result.

| Window | Deliverable and owner | Exit decision |
|---|---|---|
| Days 1–14 | Clinical lead and engineering deliver items 1–2, AI scope disclosure and a shift-end exceptions view. Operations observes 30 representative visits at each of two partner clinics. | All seeded due work reconciles, all routes have owners, no unauthorised views or duplicate completions. Confirm named downtime leads and a recovery rehearsal before real records. |
| Days 15–30 | Reception and product deliver repeat check-in, duplicate resolution and a print-friendly outage register. Engineering adds CI for backend, frontend, build and critical emulator journeys. | Median repeat visit registration at most 30 seconds. No wrong chart in ambiguous-family fixtures. A second operator can reconcile every downtime entry with original times and idempotent references. |
| Days 31–45 | Patient lead tests a bilingual visit summary. Clinical lead pilots one high-volume non-dental template and editable longitudinal care plan with relevant follow-up tasks. | At least 8 of 10 participants find the next step unaided. All revoked grants fail. Compare documentation time with baseline, aiming for 20% less without more corrections. |
| Days 46–60 | Finance and onboarding deliver source-to-charge exception reports, import preview, reversible staging, tenant setup checklist and a restore rehearsal. | Two weeks with no unexplained duplicate or missing charges. Every order is pending, billed, cancelled, waived with authority or explicitly flagged. Verify restored records against control totals and record recovery time. |
| Days 61–90 | Product and operations review clinic retention, delivery failures, near misses, cost per completed visit and willingness to pay. Integration lead rehearses one partner lab connection. | Both partners use the product on most scheduled days, at least one agrees to continue on paid terms, cost fits the proposed price, and matching, duplicates, amendments and downtime are reconciled. Otherwise address the measured blocker first. |

Start each morning on **Due now** with patient context, owner, deadline, one primary action and last refresh. At shift end show outstanding handovers and unassigned work. On phones keep the patient and next action visible, use one column and avoid requiring horizontal scroll. A manager sees aggregate exceptions with authorised drill-down. A platform owner sees commercial and operational counts only.

## Measuring progress without runaway reads

The existing [KPI service](../backend/clinical/metrics.py) supports on-demand operational, appointment, finance, flow and clinical reports. Keep the report selection, Fetch action, session cache and last-updated timestamp. Add daily aggregates for the following measures with drill-down restricted to permitted records.

- **Primary measure** — Of distinct obligations due in the period, how many were completed by their original deadline? Report accepted handovers separately. They change ownership, never completion. List late, still open, cancelled with reason, missing due time and missing owner separately. Reconcile totals against source versions.
- **Workflow** — Median and 90th percentile registration, arrival-to-clinician, report-to-review and consultation-to-signature times by service. Show missing events, corrections and cancellations.
- **Business** — Active days over scheduled days, first completed visit, shifts with unresolved variance, unexplained orders, paid renewals, support hours and infrastructure plus AI cost per completed visit. Keep patient identifiers, audio and clinical text out of product telemetry.

The local [emulator scenario](../tests/emulator_load.py) observed maxima of 8 reads per desk refresh, 5 per TV or patient queue refresh, 9 reads and 7 writes per walk-in, and 17 reads and 7 writes per start. One worklist request each used 6 reads for reception, 9 for a clinician and 5 for nursing. These small samples are not production bills or throughput guarantees. The ten simultaneous patient reads share a session.

| Eight-hour illustration | Standard refresh | Lower reads |
|---|---:|---:|
| One visible two-room TV at 15 seconds | 9,600 | 9,600 |
| Two desks at 60 or 120 seconds | 7,680 | 3,840 |
| Twenty 15-minute queue sessions at 25 seconds or one initial read per session | 3,600 | 100 |
| One clinic, scheduled refreshes only | 20,880 | 13,540 |
| Three clinics sharing a project | 62,640 | 40,620 |

At three clinics, even the reduced example leaves only 9,380 reads against the [Firestore free allowance of 50,000 reads per day](https://firebase.google.com/docs/firestore/quotas) before clinical activity, manual refreshes, retries, reminders or backups. At 100 visits per site, walk-in plus start alone could add 7,800 reads using those sample maxima. Prefer lower polling for pilots, time-bound TV activity and measure actual per-visit cost before quoting a plan. Establish a paid infrastructure allowance in pricing. Keep safety-related updates and manual refresh available. Rehearse peak concurrency, independent sessions, alert-worker failures and cold starts before adding sites.

## Market position and expansion gates

[Practo Ray](https://www.practo.com/providers/clinics/ray) advertises scheduling, patient sharing and reminders. [Eka Care](https://www.eka.care/) markets AI documentation and prescription workflows. [Bahmni](https://www.bahmni.org/feature-list) covers clinical, lab, inpatient and imaging workflows. These vendor descriptions establish competing capabilities. They provide no comparative outcome evidence. Compete on observable handoffs, short setup time, transparent costs and a patient experience that works on a shared phone.

1. Start discovery with one laboratory now. Agree patient matching, acknowledgements, retries, corrected reports and reconciliation. In parallel, identify the intended ABDM roles and verify the current sandbox path using [NHA guidance](https://abdm.gov.in/strapicms/uploads/Guidance_Document_for_ABDM_Compliant_HMIS_LMIS_d066e52a6d.pdf). Only describe integrations as live after partner acceptance.
2. Before expanding beyond pilots, assign owners for data retention, access reviews, incidents and recovery. The [current recovery tool](../OPERATIONS.md) rehearses a bounded snapshot in isolation. Confirm actual backup scheduling, independent recovery access, external configuration and restoration into a clean environment. Review local privacy, prescribing and billing requirements with qualified advisers.
3. Validate one ward with nurses, pharmacy, finance and diagnostics. Rehearse medication exceptions, late results after discharge and a full outage. Defer broad inpatient rollout, nationwide exchange, automated claims and additional AI automation until the preceding workflows are demonstrated.

Stop an affected rollout for wrong-patient activity, disclosure across tenants, a missing urgent task, duplicated financial posting, conflicting occupancy or failed recovery. Reconcile the source records and repeat the exercise before resuming.
