# Phase 9 · Workflow and shift handover

[Operator steps](../ORGANISATION.md#phase-9--requests-and-shift-handover) · [Finding and original acceptance criteria](23-product-review.md) · [Roadmap](21-product-roadmap.md)

The same **Pending actions** entry point serves the staff roles. The patient and organisation views continue to use their own authorised records. No platform owner receives patient requests. Single-chair workspaces keep the original inbox. Activate the parallel outpatient roster for the team routing below.

## Responsibility and privacy

| Source | First responder | Exception procedure |
|---|---|---|
| New visit, reschedule, cancellation | Reception within the tenant | Acknowledge, change the booking through the schedule, then reply. Requests do not mutate bookings. |
| Billing correction | Cashier or supervisor with a current facility grant | Check the financial source before replying. A billing-only delegate's correction is routed here. |
| Refill, shared history, other corrections, recalls | Active clinician in the chosen facility and service | Choose the appropriate specialty in the portal. Legacy requests without a service use the facility's active clinical pool. An internal recall stays with staff. |
| Order-linked report | Eligible clinician on the order | Use the order to review the submission and link the document. Other requested reports retain the chart review process. |
| Result and further action | Ordering clinician or eligible cover | The verifier handles urgent direct contact, missing coverage and overdue review. Check unresolved work even after release. |
| Failed push | Reception, relevant facility manager or intended staff member | Verify recipient independently, contact through an approved alternative, then log the result. No resolution of the original task is implied. |

An eligible team with one available person gets an automatic owner. With several available people, an unassigned item shows minimal information until claimed. A named recipient may review a handover before accepting. An expired offer transfers nothing. The active owner can withdraw, and a colleague must give a reason for an overdue takeover. Away dates cover requests through the selected date in IST. A temporary substitute who acts becomes the recorded owner. Roster and finance grant checks still apply. A staffing or overdue exception shown to another team omits the patient name and request text.

Requests and report reviews are separate. Acknowledgement may send a reply, but the original due date remains. A clinician can set an optional team recall while signing a visit. The reminder is written with the signed visit, so retries cannot create an extra task. Clinical follow-up dates are calendar days in IST. Result reviews use exact timestamps. Default deadlines for new reviews are immediate for urgent reports and 24 hours for routine reports. A facility manager should record locally agreed values before use. A corrected result gets a new review, retains any outstanding follow-up and preserves the previous deadline in the order history.

## Storage and read budget

- [Routing](../backend/actions/routing.py) resolves current assignments from the directory, staff roster, operational grants and one workflow settings document per tenant. Request events and command receipts are transactionally stored alongside the existing inbox. The patient's copy excludes internal handover reasons and assignment details.
- [Diagnostic deadlines](../backend/actions/deadlines.py) track the earliest obligation on each 32-order source page in that facility's existing index header. The first worklist looks at up to four priority pages per facility plus the current page and independently pinned urgent work. It reconciles up to two previously unindexed pages per facility on each open. There is no collection-wide migration. Refresh while reconciliation remains outstanding. Verify the fully paged list against open orders before rollout.
- The shift summary is a filtered view of the current staff member's loaded work. It includes earlier days and indicates partial coverage. Page loads retain the original overview timestamp. Use Refresh after a shift change or concurrent update. It is not a signed ledger, a historical census or a facility-wide guarantee.
- The [reminder worker](../backend/notifications/reminders.py) uses the existing private scheduler. When enabled and staff devices exist, it checks requests and rotates one facility and one due page per tick. It rechecks eligibility before delivery and deduplicates the generic daily digest per device. Individual event notifications are separate. Terminal invalid-token and retry failures create recovery items. A missing registration, an expired session or unavailable messaging service cannot guarantee a delivery-failure entry. Urgent work requires direct human contact regardless of messaging.
- A two-room local [load sample](../tests/emulator_load.py) measured 8 reads for reception actions, 10 for a clinician and 5 for nursing, one request each. Ordinary polling retained maxima of 8 desk reads and 5 reads each for TV and patient queue. A walk-in measured 9 reads and 7 writes, starting a visit 17 reads and 7 writes. These are small synthetic samples. Actual reads vary with active facilities, due pages, retries and authorisation checks. No additional browser polling or scheduled cloud service was added.
- This release retains the small-clinic inbox, patient request history, urgent index and device outbox. Monitor document sizes and queue depth. Partition or archive before increasing volume beyond those bounds. A large tenant needs a separate load rehearsal and an agreed budget.

## Rehearsal and rollout

1. Rehearse with fictional records using the two-room demo. Submit a booking request and a clinical request in separate sessions. Try an unauthorised role. Verify the requested service, claim race, acknowledgement, handover, absence and closure. Confirm a repeated command returns one receipt.
2. Review an urgent result older than the most recent page. Set a further action, release the report, correct it and change the covering clinician. Check both the clinician and verifier lists and verify the eventual follow-up completion. Rehearse a network outage and a failed notification separately.
3. Review all open requests, previously submitted reports, legacy deadlines and clinical staffing with the facility. Older requests without a site are assigned to the primary facility. Reconcile ambiguous records manually. Verify permitted processing, reminder settings and escalation staffing locally.
4. Release compatible API, client and private scheduler revisions together. On rollback, preserve the workflow data and keep a compatible reader for outstanding work. Do not hand a mixed-role inbox back to an older unrestricted client. Confirm live scheduler history and perform an opted-in fictional device delivery separately.

Run the critical checks from the repository root with the virtual environment active. The browser test uses Chrome in disposable profiles with synthetic payloads. Set `CHROME_BIN` if needed.

```powershell
python -m unittest tests.test_workflow tests.test_actions tests.test_operations tests.test_notifications -q
python -m tests.emulator_tests --workflow
python -m tests.emulator_tests --load
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
node frontend/tests/workflow-layout.mjs
```
