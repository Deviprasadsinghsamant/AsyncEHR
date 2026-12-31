# AsyncEHR product roadmap

**15.5 · Stabilisation** · [Release and recovery](31-stabilisation.md) consolidates custom-domain access, regression checks, offline recovery and owner operations. Live external interchange, professional validation, gateway billing and hospital acceptance still require separate work.

**Phase 15 implementation** · [Clinical quality](30-clinical-quality.md) adds specialty lead review of template versions and language-specific measurement of omissions and incorrect additions. Facilities supply authorised evaluation pairs and reviewer decisions.

**Phase 14 implementation** · [Partner interoperability](29-interoperability.md) starts the first Months 4–12 priority with file-based lab orders, independently verified results and permissioned facility summaries. Live partner acceptance and national exchange remain separate milestones.

**Phase 13 implementation** · [Partner pilot review](28-pilot.md) covers activity, pricing, safety, two-partner comparisons, approved case studies and a synthetic lab rehearsal. Real pilot data, partner agreements and lab acceptance remain external milestones.

**Phase 12 implementation** · [Service reconciliation and onboarding](27-reconciliation.md) adds source checks, review history, import rehearsals, timed setup and verified restore comparisons. The two-week reconciliation target and production recovery time still need clinic validation.

**Phase 11 implementation** · [Bilingual visit summaries and ongoing care](26-visit-summary.md) bring released next steps to the portal and follow-up plans into general medicine visits. Usability and documentation-time targets remain pilot measurements.

**Phase 10 implementation** · [Registration and onboarding](25-registration.md) includes phone and card lookup, shared-number safeguards, migration and downtime recovery. The check-in timing target still requires a pilot.

**Phase 9 implementation** · [Patient requests, diagnostic deadlines and shift handover](24-workflow.md) extend the role-based dashboard. Site validation, latency measurements with independent users and clinical approval of local deadlines remain pilot decisions.

**Progress update** · The first worklist, shared clinical history and per-clinic packages have shipped. Use the [release review and revised sequence](23-product-review.md) for outstanding work and pilot decisions. The original schedule below records the hypotheses to test.

**Product promise** · Every person involved in a visit should know what happens next, who owns it and when it is due. A clinic should be able to run its busiest morning from affordable phones and a shared reception computer.

## Where to compete

Start with independent multispecialty outpatient teams in India that coordinate walk-ins, bookings, diagnostics and follow-up across two to ten clinicians. Expand inpatient use one validated department at a time. The long-term customer is the healthcare institution. The first buying decision is whether the front desk and clinicians want to keep using the system after a busy week.

[Practo Ray](https://www.practo.com/providers/clinics/ray) already markets digital records and appointment reminders. [Bahmni](https://www.bahmni.org/feature-list) describes registration, clinical, inpatient, lab and radiology capabilities. These public feature descriptions establish a baseline. They give no evidence of relative usability or outcomes. Test our advantage by observing how easily a real team hands work to the next person, recovers from interruptions and avoids duplicate entry.

## First 90 days

These are proposed experiments and decision criteria. No targets below are measured customer outcomes.

| When | Owner and deliverable | Decision to continue |
| --- | --- | --- |
| Weeks 1–2 | Product lead observes a receptionist, nurse, doctor and cashier at two partner sites. Time at least 30 representative visits per site. Include shared family phone numbers, a return visit and a failed connection. Use fictional cases for demos. | Document the three most frequent delays and their baseline times. Confirm a partner will pilot and nominate a clinical and operational owner. |
| Weeks 3–4 | Design and engineering deliver one role-specific **Next actions** view. Each pending task shows owner, due time, patient context and the single next authorised action. Begin with unreviewed results and referrals. Reassign with a reason and retain the audit trail. | Every seeded item survives sign-out, shift change and a second operator's update. No unauthorised rows, duplicate closures or missing urgent items. |
| Weeks 5–6 | Reception and clinical leads trial fast repeat check-in and specialty-specific defaults. Reuse verified details, display the selected patient and service, and preserve intentional edits. Provide a printable fallback and explicit reconciliation after an outage. | Aim for a median repeat check-in of 30 seconds or less and 20% less after-visit documentation time versus the same team's baseline. Review every wrong-chart near miss before expansion. |
| Weeks 7–8 | Patient lead tests a mobile visit summary in English and a partner-selected local language. Show queue, next appointment, next action, released reports, treatment progress and balance. Test family access on shared phones. | At least 8 of 10 participants find their next step unassisted. Revocation protects all dependent records. No private notes or sensitive notification text. |
| Weeks 9–10 | Operations lead and finance reconcile every source order to a charge, cancellation or approved waiver. Make exceptions visible before closing the day. Build a repeatable onboarding checklist with a preview of imported records, duplicate resolution and rollback rehearsal. | Two consecutive reconciled weeks, zero unexplained duplicate charges, a verified restore drill and a documented clinic setup time. |
| Weeks 11–13 | Founders review usage, costs and willingness to pay with the partners. Trial per-facility pricing with included staff and explicit usage allowances for optional services. Publish a permissioned case study with denominators. | Expand only if both sites use the workflows on most scheduled clinic days, at least one agrees to a paid continuation and the measured cost per completed visit supports the price. |

### Pending actions pilot

A clinician finishing a consultation orders a lab test. Once the verified report arrives, the assigned clinician sees an outstanding review. A covering clinician can accept an audited handover. The review records whether the result was discussed, further action is due or no follow-up is needed. A notification alone never closes the task. Show a patient only the released report and the authorised next step.

Use the existing order and referral identifiers as the source of truth. Update a bounded per-facility worklist transactionally with the underlying event. Resolve permissions when reading and acting, even on a retry. Load the first page on demand, display the last confirmation time, and refresh after an action. Reconcile against open source records before pilot launch. Practice handling unavailable notifications with a staffed fallback.

### Implementation and handover checks

The shared sidebar opens the role-specific worklist. Staff request `GET /api/v2/actions` only on opening, refreshing or paging. The patient and owner screens derive actions from their existing authorised views. Search and urgency filters run locally over loaded rows. Counts apply to the pages loaded so far. Check the timestamp after returning from another workflow.

- The source order, account, shift, queue entry, referral or care task remains authoritative. Reopen or refresh after changes. Opening the task rechecks access. No separate task dismissal can close clinical work.
- Each diagnostics or finance page contains at most 32 index entries. Fully resolved pages are skipped when marked settled and become visible if work reopens. Older unmarked pages are still accessible. Critical diagnostic alerts are included independently of order pagination. Check outstanding earlier pages before signing off a shift.
- Pending result cover remains with the sender until acceptance. After acceptance, the covering clinician handles the review through the agreed date. A verifier can arrange contingency cover. Further action stays open until explicitly completed. Rerouting an unaccepted referral requires an active alternative in the same facility and a reason. Accepted referrals remain tied to their original encounter.
- Medical history resolves the chart from a current care context on each read. The chart key is tenant-local. Shared history includes signed clinical timeline entries with attribution, subject to visibility restrictions. Existing author-only markers are preserved. The historical record excludes private working notes and the contents of unsigned drafts.
- Verify with fictional data using `tests/test_actions.py` and `frontend/tests/actions.test.js`. Before a real pilot, compare all open source items against each role’s fully paged list. Rehearse expired cover, unavailable notifications, an overdue referral, an independent variance approval and a chart opened by a second clinician. Record discrepancies and assign a human escalation owner for the shift.

See [feature controls](22-clinic-feature-controls.md) for the commercial rollout and downgrade behaviour.

## What to measure

- **Primary outcome** · Of follow-up tasks due during the period, report the fraction acknowledged and completed or handed over by the deadline. Show completed, handed over, still overdue, cancelled and missing-deadline counts separately. Keep the original deadline for measuring lateness. Never count an unaccepted transfer as success.
- **Speed** · Median and 90th percentile check-in, arrival-to-clinician and consultation-to-signature times by service. Report missing timestamps, cancellations and bypassed intake separately.
- **Reliability** · Investigate every wrong-patient action, lost urgent result, duplicated financial event, failed restore or conflicting bed assignment. Pause the affected rollout immediately.
- **Adoption** · Active clinic days divided by scheduled days, weekly active users by role, time to first completed visit, support requests and retained paying facilities.
- **Cost** · Read and write volume per completed encounter, idle TV and queue traffic, storage growth, request latency, cold starts and integration spend. Report project-wide totals alongside facility estimates.

Use existing events for measurement. Keep reports user-initiated with a timestamp and scoped cache. Avoid sending identifiers, clinical text or audio to product analytics. Check [Firestore quotas](https://firebase.google.com/docs/firestore/quotas) and [Cloud Run pricing](https://cloud.google.com/run/pricing) against actual shared usage before adding sites. Rehearse the expected peak with independent users and track contention. Raise capacity only after measuring bottlenecks and agreeing a cost limit.

## Months 4–12

1. **Interoperability** · Select one real lab and one partner facility. Test patient matching, acknowledgements, duplicate and corrected results, downtime and reconciliation. Explore [ABDM guidance for HMIS and LMIS](https://abdm.gov.in/strapicms/uploads/Guidance_Document_for_ABDM_Compliant_HMIS_LMIS_d066e52a6d.pdf) and confirm the applicable [sandbox](https://sandbox.abdm.gov.in/) requirements before implementing consent-based record exchange. Claim integration only after acceptance.
2. **Clinical quality** · Have specialty leads review versioned templates and compare dictated notes against clinician corrections on authorised evaluation data. Measure omissions and incorrect additions by language. Retain explicit clinician review and a fully manual path.
3. **Hospital expansion** · Validate one ward with pharmacy, finance and diagnostics. Use [the eight-phase review](20-production-review.md) to rehearse shift handover, stock reconciliation, discharge, late results and recovery. Require site acceptance before opening another service.
4. **Repeatable sales and support** · Offer a fictional role-based tour, migration preview, training scripts, export instructions and a clear escalation contact. Review customer losses and support themes monthly. Prioritise repeated workflow failures over expanding the feature catalogue.
