# Phase 14 · Partner interoperability

This implements the first item under Months 4–12 in the [roadmap](21-product-roadmap.md). It extends the synthetic [pilot rehearsal](28-pilot.md) into staff-operated file exchange with an approved lab and a partner facility. The file contracts are specific to AsyncEHR. They do not implement a live network connection or national exchange.

## Before onboarding

1. Agree on the two endpoint codes, named staff, alias matching, correction and rejection procedures, escalation contacts, expected turnaround, permission evidence and an authenticated transfer channel. Use fictional records until both sites accept the workflow.
2. As organisation owner, select the clinic in **Administration**, open **Partners** and choose the facility. Load its directory. Enter the local code, remote code, partner type, display name and the agreement reference. Register the reverse pairing at the receiving facility. The owner directory has no charts or clinical content. Changes are versioned, audited and limited to 40 counterparties per facility.
3. For labs, enable outpatient diagnostics at the facility, assign the clinician and an independent result verifier. For summary exchange, enable Hospital services and Record exchange, and grant the attending doctor the module. The existing clinic feature, roster and site restrictions apply. An approved partner does not create a staff login.
4. Independently verify the patient at each endpoint. Agree on a patient alias for this facility pair. Record the permission reference and inclusive expiry date in India Standard Time. The alias is bound to one local chart for the pair. No local chart ID, date of birth or phone number is required in a packet. Clinical text can still identify people. Only include material within the agreed scope.
5. Use a controlled workstation or managed phone. Inspect the packet and confirm the recipient. Transfer JSON files via the approved channel. They are plaintext files. Matching a code does not authenticate its sender. Verify the channel separately, avoid shared download folders and follow the clinic's file handling policy. Pausing or withdrawing cannot retrieve downloaded copies.

## External lab

In a signed visit order a laboratory test with destination **External**. In **Orders & results**, open that order. Select **Prepare lab order**, the agreed partner, alias, permission expiry and due date. Check the six-character chart suffix. Open the download action and inspect the order. The packet ID stays the same after an interruption. Retry only when the partner has checked for a prior receipt. A download is not an acknowledgement.

An example order follows. Replace example values using the actual downloaded order, including the exact test name. JSON field names and values are case sensitive.

```json
{"schema":"lab-order.v1","id":"ORDER-01","from":"HERE","to":"LAB01","subject":"ALIAS-01","test":"Example test","ordered":"2026-12-22T09:00:00+05:30","priority":"Routine"}
```

The lab sends one acknowledgement and then a separate result. Use **Receive reply** for each message.

```json
{"schema":"lab-ack.v1","id":"ACK-01","from":"LAB01","to":"HERE","subject":"ALIAS-01","order":"ORDER-01"}
```

```json
{"schema":"lab-result.v1","id":"REPORT-01","from":"LAB01","to":"HERE","subject":"ALIAS-01","order":"ORDER-01","test":"Example test","accession":"SPEC-01","version":1,"replaces":"","reason":"","performed":"2026-12-22T10:00:00+05:30","author":"Fictional lab","urgent":false,"narrative":"Training only","observations":[{"name":"Example","value":"Demo","unit":"sample","reference":"Training only"}]}
```

- Check identity, direction, order, acknowledgement, accession, test and time. A repeated identical lab reply creates no new result. Reused message IDs with changed content are rejected. An independent verifier checks the preliminary report. Returned drafts require a fresh message ID. Urgent work follows the existing diagnostic escalation flow.
- A verified report enters clinician review. Record the outcome and release separately. Nothing is automatically prescribed, released or billed as in-house work. For a correction use a new message ID, the same accession, the next integer version, the last verified message ID in `replaces` and a nonempty reason. Verify the correction independently, review again and check the previous version's disposition.
- Use worklist status filters, the order's history and due dates to reconcile each register page. Follow up directly on missing acknowledgements and overdue results. On interruption, log the outage and retain the original order reference. Do not submit a second order merely because a response was delayed. Patient-requested uploads remain a separate pathway.

## Partner facility

Open **Hospital services → Record exchange** and record permission against the verified chart at both ends. A new exchange represents one direction and its subsequent corrections. Prepare a minimal reviewed summary. A queued retry reuses the original message. Link the receiving facility's approved sender and alias before staging the file.

```json
{"schema":"summary.v2","id":"SUMMARY-01","from":"HERE","to":"THERE","subject":"ALIAS-01","summary":"Fictional handover","version":1,"replaces":"","reason":""}
```

The recipient reviews the staged summary and explicitly files or rejects it. Filing creates an internal record and an acknowledgement. Return the acknowledgement to the original sender, who matches it to the prepared summary.

```json
{"schema":"summary-ack.v2","id":"RECEIPT-01","from":"THERE","to":"HERE","subject":"ALIAS-01","reference":"SUMMARY-01"}
```

An amendment must reference the last filed version. Filing supersedes the earlier summary and retains its history. A rejected or conflicting message must be reconciled with the original sender. Reconcile both parties' logs before preparing replacement work. Existing legacy cases retain their original fixture format. Never pass between fixture and partner formats by changing a schema name.

## Acceptance and limits

- Validate matching, intentional mismatch, duplicate replay, conflicting ID, wrong order, amendment gap, pause, expiry, withdrawal, interruption and recovery with each partner. Check that the former delivery and clinical state remains traceable. Record owners and the external acceptance reference. There is no automatic outbound transport or background polling.
- Packets are limited to 12,000 characters. Codes use letters, digits, underscores, dashes and dots. Order worklists reuse the existing paged register, daily reminders and role filters. Partner details load on demand. Download rechecks the original record. Direct reads and small receipt documents avoid a collection scan. Project limits and deployment costs still depend on actual usage.
- The intended national exchange roles are a health information provider for outbound records and a health information user for inbound records. See [NHA guidance on HIP and HIU onboarding](https://abdm.gov.in/strapicms/uploads/HIP_HIU_Guidelines_f85df336ec.pdf) and the [ABDM sandbox](https://sandbox.abdm.gov.in/sandbox/v3/). Confirm current onboarding, participant IDs, authorised consent flows, interface versions and acceptance criteria in the approved sandbox account before implementing that separate connector. No live ABDM access, certification or partner acceptance is claimed.
- Critical checks use `python -m unittest tests.test_interoperability`, `python -m tests.emulator_tests --interop` and `node frontend/tests/workflow-layout.mjs --interop` after a frontend build.
