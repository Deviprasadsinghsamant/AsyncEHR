# AsyncEHR release review

**Release decision** · Ready for a supervised rehearsal with fictional records. Keep live hospital services disabled until the target facility has completed the checks below. This review covers the repository and local runs. It does not establish the state of a deployed revision.

[Implementation plan](18-implementation-plan.md) · [Operator walkthrough](../ORGANISATION.md) · [Deployment checklist](../DEPLOYMENT.md) · [Partner boundaries](19-partner-modules.md)

## Eight-phase review

| Phase | Implemented controls and rehearsal coverage | Evidence still needed from the target site |
| --- | --- | --- |
| 1 · Directory | Tenant-scoped access, primary facility, services, rooms, clinicians and dated assignments. Read-only transition report, manager permissions and revision checks. | Confirm roster, registration dates, room names and least-privilege access with each role. Review the full forward booking period. |
| 2 · Outpatient | Duty-based scheduling, queue and room locks, request replay and independent doctor lanes. Older clients must refresh before posting. | Reconcile previously issued tickets, online slots and booked appointments. Exercise two desks competing for the same patient and room. |
| 3 · Patient queue and TV | Paired token screens, revocation, stale display blanking, private patient status and selectable polling budget. | Check actual TV placement, sleep and reconnect, clock rollover and the fallback call procedure on a lost connection. |
| 4 · Clinical | Nursing intake, shared clinical history, specialty forms, referrals, draft protection, signing and versioned correction. Referrals allow another authorised doctor or dentist. | Clinicians must verify local templates, prescribing permissions, printed output and handoffs. Check data processing permissions and live provider configuration separately. |
| 5 · Diagnostics and finance | Permissioned orders, verification, corrected reports, critical follow-up, source-linked charges and tills. Recovery checks distinguish facility postings from legacy postings. | Reconcile opening balances, tariffs, taxes, refunds, cash close and result escalation against signed examples. |
| 6 · Wards | Single active primary facility, paused startup, dated grants, holds, simultaneous bed claims, transfers and handovers. | Walk through physical beds, admission identification, occupancy, cleaning, midnight charges and downtime recovery with the ward team. |
| 7 · Inpatient continuity | Medication schedules, batch stock, tasks, discharge, release, follow-up and settlement. | Validate the supported whole-unit, single-batch workflows with pharmacy. Keep unsupported regimens outside this workflow. Confirm late results, medication reconciliation and patient handover. |
| 8 · Partner services | Ten independently controlled services, release evidence, separate specialty permissions, recipient checks and bounded manual message validation. | Complete service-specific validation. Manual exchange envelopes, device messages and payer events do not establish a working connection to a partner. Obtain interface specifications and test endpoints before integrating a real feed. |

## Controlled rollout

1. Keep a compatible previous revision available. Identify the exact clinic ID and primary facility. Record downtime owners, recovery targets and paper fallback. Back up the correct tenant and complete a restore drill before changing its workflow.
2. Under **Team & services**, initialise the directory and review legacy scheduling in windows of 1–31 days. Record counts by date, unresolved assignments, open tickets and published slots. The review is read-only and repeatable. Finish active visits. Follow the [outpatient transition](../ORGANISATION.md#phase-2--parallel-outpatient-care), reschedule unresolved bookings and republish availability. Recheck every window. Activation is one-way. Do not edit Firestore flags to roll it back.
3. Update the UI and API together. Cloud Run API POSTs use `X-Clinic-Protocol: 2` apart from logout. A 426 response means the request was rejected before application work. Reload the installed client, check the current chart and retry. After a lost response or 503, check the authoritative record first and retain the original request ID for replay. Never blindly resubmit charges, medication administration or a signed visit.
4. The default Cloud Run hospital allowlist is empty. After operational approval, the deployment owner can set `HOSPITAL_TENANTS` on the serving revision to exact comma-separated tenant IDs without spaces. Use the existing `CLINIC_ID` for the original clinic, or the full `org-…` ID. The fictional tenant is excluded. The backend also requires a Cloud Run service, Firestore storage, an active facility and authorised staff. Review the proposed revision privately before moving traffic.
5. Enable parallel outpatient care and facility billing. Under **Team & services → Hospital service access**, choose the primary site. Start with wards and pharmacy. Record the registered clinical lead, a different operations lead, training and recovery references and the partner review reference. Use no patient details in these fields. Recording a review leaves intake paused. The application records supplied evidence and cannot authenticate external approvals.
6. Configure wards, beds, rates and dated clinical coverage in ward settings. Assign reception and pharmacy explicitly. Release each additional service individually. Assign time-limited role access and only the reviewed specialty packs. Check rejection for an unassigned and an expired account. Open intake separately once the receiving team is available.
7. If a discrepancy occurs, pause new work first. Keep the compatible build and permissions needed to finish active cases. Reconcile pending results, occupied beds, medication events, signed versions, claims and payments. After handover, revoke grants and remove the tenant from the allowlist as appropriate. Removing the allowlist entry immediately blocks access to existing work too. A code rollback cannot undo clinical or financial events.

### Recovery

`python -m operations.recovery snapshot <external-file.acbak> --live --clinic <org-id>` reads the selected live tenant and can incur charges. Omit `--clinic` only for the original clinic. Use an approved encrypted destination outside the checkout and enter the passphrase at the prompt. Run `python -m operations.recovery drill <external-file.acbak> --live --clinic <org-id>` with matching scope. The drill checks the encrypted snapshot in isolation and never writes to the live database. The helper is bounded. Plan a managed backup for larger datasets and separate continuity for any external assets, project configuration, secrets and identity systems. Record the restore time, discrepancies and sign-off. A local drill alone cannot establish live recovery targets.

## Local checks

Run from the project root with the virtual environment active. The emulator runner needs Java and a locally installed Firebase Firestore emulator JAR. It creates an isolated loopback instance and disposable document roots. No live database is needed.

```powershell
python -m unittest discover -s tests -q
python -m tests.emulator_tests
python -m tests.emulator_tests --phases
python -m tests.emulator_tests --load
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
```

The full runs covered 83 backend tests on each store and 10 frontend tests. The rollout lifecycle test substitutes the infrastructure boundary and exercises permission checks separately. It cannot verify live IAM. Browser checks at 390px and 1376px covered the clinic ribbon on scroll, desktop sidebar, mobile drawer, profile sign-out and horizontal overflow on appointments, nursing, finance, wards, pharmacy, diagnostics, hospital services and settings. Separate narrow-screen checks exercised the transition and release forms, emergency intake and specialty consultation search. Repeat on the site's physical devices and printers.

### Two-room emulator sample

Four bursts each included four staff boards, one intake, two TVs and ten requests sharing a fictional patient's session. Walk-ins and starts ran between bursts. These are instrumented point requests and staged writes, not billing telemetry or a capacity guarantee. Elapsed times include the local test client and emulator.

| Operation | Samples | Median ms | p95 ms | Max reads | Max writes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desk | 16 | 513 | 530 | 8 | 0 |
| Nursing intake view | 4 | 419 | 471 | 5 | 0 |
| TV | 8 | 488 | 511 | 5 | 0 |
| Patient queue | 40 | 436 | 497 | 5 | 0 |
| Walk-in | 5 | 91 | 99 | 9 | 7 |
| Start visit | 4 | 111 | 131 | 17 | 7 |

An eight-hour example with one two-room TV, two visible desks and twenty 15-minute patient queue visits estimates 20,880 scheduled reads. **Queue refresh → Lower reads** keeps TV refresh at 15 seconds, changes desk refresh from 60 to 120 seconds and uses manual patient refresh after the first check. The same example estimates 13,540 reads before manual refreshes. Patients must refresh after the freshness window. Include reconnects, manual views, mutations, audit writes, retries, reminders, backups and other tenants in the project budget. Inspect actual usage against [Firestore quotas](https://firebase.google.com/docs/firestore/quotas) and monitor Cloud Run and other services independently.

Before expansion, repeat with independent patient sessions, cold starts, peak concurrency and realistic document sizes. Exercise interrupted migration, restore and replay, delayed notifications, unavailable workers, a disconnected TV and failed integrations. Record actual read/write volumes and tail latency after warm-up. Stop the rollout on duplicate postings, occupancy conflicts, incorrect patient linkage, disclosure, lost critical follow-up or a failed recovery drill.
