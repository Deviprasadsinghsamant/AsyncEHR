# From one chair to a hospital

**Decision proposal · reviewed against Git revision 26c7600 · no production changes.** This is the expansion plan for AsyncEHR. Earlier documents describe the original pilot and alternative architecture. For upcoming work, use this review and documents 14–18. Product scope and implementation status are separate.

## What we should build first

Prove that two doctors with different specialties can see different patients at the same time in the same clinic. Keep the one-doctor workflow as fast as today. Then add nursing intake, diagnostics and itemised charging. Open an inpatient pilot only after the hospital can operate a whole stay, including handover, results after discharge, downtime and correction of an incorrect bill.

| Read next | Decision |
|---|---|
| [14 · Architecture, access and storage](14-care-platform.md) | Who may do what, which records own state, how to avoid collisions and manage Firebase cost |
| [15 · Scheduling, patient position and TV](15-queues-and-displays.md) | How a booking, walk-in and transfer reach the right doctor, room and screen |
| [16 · Clinical workspace](16-specialty-encounters.md) | What stays common, how specialty forms change and how nurses, prescribers and patients share records |
| [17 · Diagnostics, billing and inpatient care](17-hospital-workflows.md) | How orders turn into results and charges, and how a patient enters, moves through and leaves a ward |
| [18 · Delivery and verification](18-implementation-plan.md) | What to implement next, what to migrate and how to decide whether a phase is ready |

### A day that the design must support

At 09:00 a physician in room 2 and a dentist in room 4 start unrelated appointments. A walk-in joins the physician's line with token B17. A nurse records vitals. B17 sees B14 in progress and two people ahead. An authorised priority change makes that three. The TV shows updated tokens without explaining anyone's medical circumstances.

The physician opens B17's chart in one action, reviews prior care, signs a note and orders an investigation. The patient later sees a second clinician on the same day. Each clinician owns a separate encounter. If admitted, the ward receives a handover, an accountable attending and outstanding orders. The test is performed once and charged once. A ward transfer changes the bed history without creating a second stay. After discharge, a corrected result still has an owner. The patient sees the released documents and one understandable account.

## Review of the actual implementation

This is a source review. It does not establish current data quality, measured scale or clinical readiness. Links point to the implementation being extended.

| Area | Working baseline | Consequence and design change |
|---|---|---|
| Tenants | [Namespaces](../backend/infrastructure/tenants.py), [organisation](../backend/admin/organisation.py) and [subscription](../backend/admin/subscription.py) already isolate clinic keys and support provisioning. Subscription information shares `live`. | Keep clinic boundaries. Model facilities inside a tenant only where chart sharing is authorised. Separate entitlement checks from the queue. |
| People | [Staff](../backend/auth/staff.py) and organisation setup use Owner, Dentist and Reception. [Service](../backend/clinical/service.py) exposes the chart and draft by role. | Another dentist login does not establish clinical assignment. Introduce named practitioners, scoped duties, care-team access and server-side checks before parallel visits. |
| Registration | [Intake](../backend/clinical/records.py) resolves one name and mobile match, checks age when supplied and handles ambiguous cases. | Keep fast intake. Separate queue registration from verified chart identity. Support shared phones, temporary identities and reconciliation. |
| Booking | [Availability](../backend/scheduling/availability.py) publishes a dentist label and time, rejects another patient booking that day. [Scheduling](../backend/scheduling/queue.py) checks a single calendar. | Use stable provider, service and resource IDs. Permit non-overlapping visits with multiple services on one day. |
| Arrival | [Queue](../backend/scheduling/queue.py) has clinic-wide `live.active`, one active consultation, one version and a day counter. [Desk](../frontend/src/desk/Desk.jsx) sorts in React and polls every 30 seconds. | Move rank calculation to the server. Partition by service lane and independently reserve doctor, room and patient. Never feed [the staff board](../backend/api/schedule.py) to a TV. |
| Encounter | [Visit](../frontend/src/clinical/Visit.jsx) and [sections](../frontend/src/clinical/visitSections.js) include dentistry. [Records](../backend/clinical/records.py) stores one patient draft, FDI findings and a summary using the next scheduled appointment. | Pin templates to encounters. Preserve old signed documents. Match follow-up by care relationship, not whichever booking is first. |
| Voice and worklists | [Dictation](../backend/clinical/dictation.py) and [review](../backend/clinical/chart_review.py) assume dentistry. [Reminders](../backend/notifications/reminders.py) use a common doctor target. | Scope prompts, context, tasks, notifications and delivery checks to encounter, assignment and approved specialty. |
| Tests | [Test selection](../frontend/src/clinical/TestPicker.jsx) feeds a list of names. [Reports](../backend/documents/reports.py) handles requested patient uploads. | Add order IDs, worklists, result verification, corrections and acknowledgement. An upload alone proves neither completion nor a billable event. |
| Finance | [Ledger](../backend/billing/ledger.py) supports self-pay in paise, procedure quotes, payments, corrections and closing. Treatment sites are dental or unspecified. Daily entries and clinic version change together. | Reuse receipts and immutable documents. Account for consults, tests, consumables, stays and deposits through traceable source events. |
| Scale | [Store](../backend/infrastructure/storage.py) offers key-based transactions. [Batch](../backend/clinical/records.py) rejects JSON at 810,000 bytes. [Reporting](../backend/clinical/metrics.py) reads whole operational days. | Avoid growing patient arrays and facility-wide mutable documents. Add bounded indexes and paged history. Keep reports explicitly requested. |
| Hospital coverage | The present booking, task and treatment tools describe ambulatory visits. | A sitting is not an admission. Add structured observations, nursing shifts, order fulfilment, medication administration, bed occupancy and discharge as distinct workflows. |

## Product configurations

| Configuration | Default workspace | Optional additions |
|---|---|---|
| Solo practice | Today, one queue, one clinician, automatic service/room choice | Specialty pack, voice notes, portal, display |
| Multispecialty clinic | Filter by facility, department, practitioner and room. Remember only permitted selections. | Nursing intake, diagnostics, dispensing, cashier, referral |
| Hospital outpatient department | Registration, service lines, triage, specialist clinics, order worklists and consolidated accounts | Shared resources, multiple displays, admission requests |
| Inpatient hospital | Admission desk, ward census, assigned patients, nursing worklists, pharmacy, results and discharge | Specialty units, theatre, payer integrations and external systems after separate validation |

A hospital can adopt outpatient services before wards. A clinic never has to configure beds. Enable features per facility with separate entitlement, readiness and user permission checks. No advertising of inpatient, emergency, claims or specialty readiness until the relevant [release gates](18-implementation-plan.md) pass.

## Proposed defaults to confirm with the first partner

India, Asia/Kolkata, INR, one existing Firestore database, mobile React and FastAPI, with general medicine plus the existing dental workflow first. Begin with named clinicians and named rooms, token-only displays, staff-published slots and self-pay. Ask the partner for its real shift roster, service fees, permission matrix, queue rules, handover forms, chart-sharing policy and examples of redacted discharge paperwork before enabling those modules. Never copy patient records into design fixtures.
