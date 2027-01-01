# Phase 10 · Registration and onboarding

## Getting started

Open Registration in the clinic sidebar (under **Manage clinic** for a dentist or manager), or use `/c/<clinic-code>/registration`. The single-clinic path is `/registration`. This is a staff workspace. Use the usual clinic login.

- Reception and dentists can find or register patients, review identities, issue or revoke cards, and reconcile paper entries.
- Team members with clinic-wide directory management in reception, dentistry, medicine or facility administration can review setup. A site-specific grant cannot change tenant-wide settings.
- Clinic-wide reception managers can migrate demographics. Clinic-wide dentists and doctors can also import a dated historical summary. Facility administration alone grants no patient search or import rights.
- A patient can display their own issued card in **My records**. Family links describe relationships only. Manage separate portal permissions through the existing grants workflow.

The setup checklist records review of staff and services, extra fields, existing records, a rehearsal and the outage plan. Consult the organisation administrator for team invitations. Changes are versioned. Reopen an older form after settings change. Configure up to eight additional text, date or dropdown fields. Required values apply to new registrations and edits of those fields. Existing charts can check in without re-entering answers.

## Reception

Enter a complete mobile number or scan a patient QR image. Check another identifier before selecting the chart, particularly for shared phones. The scanner processes the image locally. A code contains an opaque reference, unusable as a login. Replace or revoke lost cards. The previous code stops working. A phone lookup returns candidates from that tenant's existing phone index. Similar spelling is a review signal only.

In **Patients**, compare two charts and record why they are distinct, or choose the second as preferred. Resolve active care, drafts, bookings and family links before retiring a duplicate. Both charts and signed histories stay intact. No clinical information, portal access or balance is moved. Review both histories through the existing authorised clinical workflow. To undo, open the duplicate, find the preferred chart and record a reason. Issue another card if needed.

## Migration runbook

1. Use a backup and verify source totals first. Download the current template and use a consistent source name for all batches. Preserve external IDs as text. Source plus external ID identifies a record, ignoring case.
2. Supply UTF-8 comma-separated data with `external_id,name,phone`. Optional columns include `dob` or `age`, `summary` with `visit_date`, and the configured labels. Dates use YYYY-MM-DD. Exclude attachments, financial transactions, active orders and credentials.
3. Preview up to 20 rows at a time from a file of up to 500 rows or 1 MB. Inspect each shared number. Choose a separate chart, an existing chart or skip. Linking keeps the existing demographics. Historical summaries enter the chart unreleased. Do not treat an imported summary as a new order.
4. Stage the decisions, review totals and confirm. Staging can be resumed or discarded by its author. Source data for that batch is cleared on discard or commit. Changed matches require a fresh preview. Reopen the file after a refresh to continue further batches. Already committed IDs are recognised.
5. Compare source and destination counts, reconcile skips and check authorised chart samples. Commit is atomic per batch, with retry protection. There is no automatic deletion of committed charts. Rehearse restoration in an isolated environment before live migration.

## Downtime

Print numbered sheets in advance, using the print button again for each fresh set. Store completed sheets securely. Do not duplicate a numbered page. Record the original arrival in IST, patient details, service and operator.

After connectivity returns, check for existing visits. Use Walk-in with the downtime option only for people still waiting. Enter past arrivals in **Downtime** against the correct chart without recreating a queue visit or billing event. Write the six-character chart suffix on the paper. A second staff member compares it to the patient and the original time, then verifies or returns the entry with a reason. The original operator can correct returned entries. A linked queue slip retains its ticket, patient and original arrival. Escalate an incorrect live ticket through clinical correction procedures. Reconcile paper counts and all associated orders, notes and charges separately. Never save patient lists to browser storage for outage use.

## Cost and release checks

The new screens use on-demand reads and bounded, tenant-scoped documents. No new polling, collection scans, external QR service or scheduled jobs. Reads involving patient data are audited. Migration revalidates source IDs, phone matches and configuration at preview, staging and commit. Budget for those reads plus chart, audit and receipt writes. Finish or discard staged work promptly. The limits are 15 staged batches and 150 open slips per clinic. Free-tier usage depends on overall project traffic.

Critical automation runs the registration suite on isolated SQLite and a loopback Firestore emulator, builds the application and checks four viewport widths in headless Chrome. No real project credentials are needed. The pilot still needs a physical printer and camera check, a two-operator rehearsal and measured repeat check-in times. The 30-second median is a target.

- `python -m unittest tests.test_registration`
- `python -m tests.emulator_tests --registration` with Java and the Firebase Firestore emulator installed
- `npm --prefix frontend run build`
- `node frontend/tests/workflow-layout.mjs --registration` with Chrome installed
