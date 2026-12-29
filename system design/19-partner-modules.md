# Phase 8 · Partner modules

[Implementation plan](18-implementation-plan.md) · [Demo accounts and walkthrough](../ORGANISATION.md#phase-8--partner-modules) · [Critical integration scenarios](../tests/test_expansion.py)

## Operating boundary

Use the [hospital services workspace](http://127.0.0.1:8766/c/org-000000000002/hospital) with fictional data. Local rehearsal is restricted to the designated demo tenant. The separate [Cloud Run rollout](20-production-review.md) requires Firestore, explicit tenant selection, an active primary facility and a recorded review for each service. Existing staff sessions identify each operator. A service grant is bound to a staff ID and role. Case access, dated ward coverage, assigned teams and finance or laboratory coverage further constrain work. Managing intake alone grants no access to clinical notes.

The demo stores a clinical owner and an operations owner for each module. The seeded doctor and directory manager fill those roles during rehearsal. The table identifies the leads a partner must nominate before evaluating a module. Record names, training results, time, open risks and recovery evidence for that service. In **Manage service** pause intake independently while keeping active work available. Settings revisions retain the operator, time, training and recovery notes. Resuming requires a fresh revision. Release records are references to evidence supplied by the facility. External validation remains with the facility and its partners.

## Scope and acceptance exercises

| Service | Partner leads, clinical / operational | Rehearse | Recovery exercise |
| --- | --- | --- | --- |
| Emergency | Emergency lead / intake supervisor | Register an unidentified arrival without an outpatient token. Record local triage, timed reassessment, named handover, identity resolution and disposition. | Cancel an unaccepted handover, reconcile a declined admission or document a departure against the temporary ID with a log reference. |
| Specialty consults | Specialty lead / records manager | Save a private assessment and sign a separate patient summary. Verify access as author, patient and family delegate. | Withdraw the release and recheck visibility. Treat copies already seen or downloaded as disclosed. |
| Referral network | Referring doctor / liaison | Two authorised staff simulate request, acceptance, return and follow-up. Record the partner, authority and due time. | Decline and redirect the request. Verify the referring doctor reviews the outcome. |
| Operating theatre | Theatre lead / coordinator | Reserve doctor, nurse, patient and room, with 15 minutes for cleanup. Prepare, record time-out and operation, hand over from recovery and confirm cleaning. | Attempt a conflicting booking. Move or cancel before preparation, or abort preparation with a reason. Verify room and stay locks. |
| Intensive care | Intensive care lead / charge nurse | Allocate one of two simulated stations to an admitted patient, record a plan, review deadline and step-down handover. | Try allocating an occupied station. Verify the receiving nurse accepts before reuse or transfer. |
| Maternity | Obstetric lead / maternity coordinator | Record a maternal episode, reviews, delivery and distinct band-linked newborn entries. These entries are internal references only. | Reject a duplicate band, reconcile the register and complete handover. |
| Blood bank | Transfusion lead / laboratory manager | Receive and quarantine a unit. Independently record screening, reservation, match, issue, bedside receipt and final trace. | Reject the wrong unit. Return a reservation to quarantine, reconcile expiry and discard when applicable. |
| Insurance | Clinical coding lead / finance supervisor | Reserve part of a facility invoice, record approval or denial, appeal and reconcile a remittance against an open till. | Dispute a mismatch and retry a receipt with the same request ID. Compare invoice due, reserved balance and till totals. |
| Device readings | Ward lead / biomedical engineer | Stage a monitor message, check the current stay and confirm chart identity before filing. | Reject wrong locations and duplicates. Reconcile the activity log to the chart after a lost response. |
| Record exchange | Records clinician / privacy officer | Record permission and a partner, stage and review an import, or prepare a summary and match acknowledgement. | Reject a mismatched patient or sender. Revoke an unfiled exchange and check the outgoing packet is unavailable for copying. |

The specialist forms cover paediatrics, obstetrics and gynaecology, orthopaedics, ophthalmology, ENT, dermatology, cardiology and mental health. Each case captures the form revision and fields. Private answers stay in the specialist case, outside AI context and portal documents. The patient sees only an explicitly released summary. The [existing encounter editor](16-specialty-encounters.md) remains available for routine outpatient visits.

## Transactions and cost

- The React client requests a service page, detail or history only when needed. List and event indexes hold up to 32 entries per page. Filtering uses the current page in memory. Check older pages for open work. Review times reflect the last refresh. There is no alarm, automatic escalation, polling worker or live monitor.
- `POST /api/v2/hospital/read` handles views. `POST /api/v2/hospital` takes a command and request ID. The service checks role and state, compares the case version, and records activity alongside related changes in one local transaction. On a stale write refresh the case. After an uncertain response verify history before issuing another command.
- The simulator shares ward, scheduling, record and invoice boundaries. A claim reserves the payer share against collection. Only reconciling the transfer creates a payment. Open unit cases hold ward transfer and discharge. Theatre preparation through recovery also holds ward shift reassignment.
- `observation.v1` requires `id`, `patient`, `device` (`DEMO-MONITOR`), `code`, `unit`, `value` and `observed`. `summary.v1` requires `id`, `patient`, `source` and `summary`. The `schema` field carries the version. The UI generates editable JSON examples. Both adapters check the selected patient and reject reused message IDs. There is no external transport, automated clinical interpretation, payer connection or standards certification.
- This implementation generates no Firestore activity for Phase 8. Before cloud use, measure reads, writes, contention, indexes, storage, audit retention and recovery under expected traffic. Free-tier coverage cannot be assumed.

## Release decision

Keep each module in simulation until that partner has approved its scope, staffing, specialty permissions, local clinical content, escalation paths, consent, downtime and reconciliation procedures. Validate actual interfaces against partner test environments, run the recovery exercise with the named team, and complete the [release checks](18-implementation-plan.md). The local tests cover selected critical paths and do not establish live hospital readiness.
