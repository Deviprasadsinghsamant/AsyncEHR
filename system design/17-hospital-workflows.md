# Hospital workflows from order to discharge

[Review](13-hospital-review.md) · [Clinical workspace](16-specialty-encounters.md) · [Delivery](18-implementation-plan.md) · [Phase 5 pilot](../ORGANISATION.md#phase-5--diagnostics-and-billing) for outpatient diagnostics and self-pay accounts. [Phase 6](../ORGANISATION.md#phase-6--inpatient-foundation) implements a local ward simulation. [Phase 7](../ORGANISATION.md#phase-7--inpatient-continuity) extends it through departure, late result review and account settlement.

The operational unit is a patient journey with distinct encounters, service orders, financial accounts and, when necessary, an admission. A single “completed” flag cannot represent all four.

```mermaid
flowchart LR
  V[OPD encounter] --> R[Referral or admission request]
  R --> A[Accepted inpatient stay]
  A --> W[Ward, rounds and transfers]
  W --> D[Clinical discharge and summary]
  V --> O[Signed order]
  W --> O
  O --> P[Service performed]
  P --> X[Verified result]
  X --> F[Responsible clinician review and follow-up]
  P --> C[Source-linked charge]
  V --> C
  W --> C
  C --> B[Account, invoices and receipts]
  D --> F
  D --> H[Released patient record]
  X --> H
```

## Diagnostics

Replace a bare list of names with order lines. Preserve old free text as historical text. A service catalogue entry contains stable code, display name, service type, performing department, allowed locations, fulfilment requirements, reporting template, effective tariff reference and retirement date. A clinician may enter a custom request, but a non-catalogued request needs service and pricing review before in-house billing. No automatic order from a suggestion, template, patient upload or historical record.

| Stage | Owner and transition | Required behaviour |
|---|---|---|
| Request | Ordering clinician, draft → ordered | Patient, source encounter, requester, service, priority, instructions, destination and accountable reviewer. One ID per line, optionally grouped. |
| Accept | Performing team, ordered → accepted or declined | Assign staff and queue, record reason and route declined work back. External referrals retain follow-up responsibility. |
| Lab fulfilment | Authorised laboratory, accepted → collected → received → performed | Track accession, patient match, timestamps, rejection and replacement links. Preserve previous attempts. |
| Imaging fulfilment | Imaging staff, accepted → scheduled → performed | Modality, site and side where relevant, resource booking and external study identifier. Keep image storage and viewers behind authorised integrations. |
| Report | Author → verifier, preliminary → final → corrected | Versioned structured observations with units and supplied reference metadata, narrative, author, verifier, source and timestamps. Retain superseded results visibly. |
| Review | Assigned clinician or named cover, pending → acknowledged → action recorded | Delivery does not mean review. New corrected results reopen review and recipient notification. Release to the portal is an explicit authorised action. |

Cancellation before performance releases capacity and records reason. After performance use a correction workflow and any required credits. Do not repeat billing on recollection, reprint or result corrections. Capture urgent findings through a named escalation and acknowledgement workflow with an on-duty backup and locally approved direct contact process. An unacknowledged urgent result remains visible to responsible staff even after discharge or a shift change. Never rely solely on FCM.

Continue [request-only patient uploads](../backend/documents/reports.py). Require an open, unexpired request for that patient, recheck at final commit and restrict download by grant. Record provenance as patient supplied. Professional verification and association with an order are separate events. Avoid storing growing study files in patient or worklist documents. Assess private object storage, malware screening, retention, authorisation and cost before adding new file types or PACS integration.

## Billable events and accounts

Extend the [INR ledger](../backend/billing/ledger.py). Distinguish a clinical event, a pending charge, an issued invoice, received money and an allocation. Store integer paise, explicit rounding and effective tariff versions. Proposed pilot rules require finance approval before enabling.

| Service | Example charge trigger | Unique source key |
|---|---|---|
| Consultation | First completed billable consultation | Encounter + service occurrence |
| Lab / imaging | Recorded performance of an in-house order line | Order line + performance occurrence |
| Procedure / therapy | Confirmed performed unit | Procedure event + line |
| Ward stay | Approved occupancy interval under the tariff | Admission + occupancy segment + tariff window |
| Pharmacy / supplies | Confirmed dispense or use | Stock movement + line |

A price suggestion, booking, test recommendation, order signature alone, admission request, reprint, report amendment and repeated button press create no billable performance. Support explicitly specified package inclusions, waived charges and external work. A price missing from the catalogue creates a visible **Needs pricing** task. Never silently turn it into a zero fee.

1. **Estimate.** Freeze offered price, quantity, included services, expiry and optional lines in a versioned quote. Patient-specific edits never modify a clinic preset. Preserve the accepted version.
2. **Capture.** At performance commit a unique charge or pending pricing obligation with department, encounter, account, service, source ID, quantity, rate, discount, tax basis and reason. Reserve the deterministic source key atomically, even if retries have different request IDs. A billing outage cannot erase clinical performance. Reconcile pending obligations before financial closure.
3. **Invoice.** Group uninvoiced charges by account and payer, reserve each line once and issue an immutable itemised document. Preserve the original OPD invoice if the patient goes inpatient. Link existing lines or explicitly transfer unbilled responsibility with a traceable adjustment. Never recopy charges from the visit.
4. **Receive.** Record payment channel, receipt, allocation and business date. A prepayment or ward deposit is unapplied until allocated. Applying it reduces the balance without generating another cash receipt. Allow partial payment and show both unbilled services and invoiced amounts.
5. **Correct.** Authorise reasoned credits, allocation reversals and refunds separately. Enforce refundable and creditable limits in a transaction. Return of cash is distinct from reducing a bill. Post late adjustments in an open period and link the original. Never edit a closed shift.
6. **Reconcile.** Per till and shift compare cash movements with actual counted amounts. Supervisors approve variance. Use immutable postings and bounded summaries, replacing the single growing daily array. Keep subscription income separate from hospital accounts.

### Acceptance ledger in rupees

| Event | Invoiced net | Allocated | Unallocated deposit | Invoice due | Net money received |
|---|---:|---:|---:|---:|---:|
| Receive ₹1,000 advance | 0 | 0 | 1,000 | 0 | 1,000 |
| Invoice visit ₹600 + test ₹500 + imaging ₹900 | 2,000 | 0 | 1,000 | 2,000 | 1,000 |
| Apply advance | 2,000 | 1,000 | 0 | 1,000 | 1,000 |
| Receive and allocate ₹700 | 2,000 | 1,700 | 0 | 300 | 1,700 |
| Credit ₹500 and move ₹200 overpayment to patient credit | 1,500 | 1,500 | 200 | 0 | 1,700 |
| Refund the ₹200 credit | 1,500 | 1,500 | 0 | 0 | 1,500 |

Invoice due = issued total less credits and current allocations. Keep excess credit separate. Net collections = captured funds less cash or electronic refunds within the selected period. Never count an allocation as a second collection. Patient statements separate deposits, pending services and expected future plan costs. For insurance later add coverage, authorisation, payer split, claim, denial, remittance and reconciliation without double counting the patient share.

## Admission, discharge and transfer (ADT)

**Phase 6 implementation.** A tenant-scoped admission claim binds a patient to one open request. The ward holds the bounded bed map and open census. Receiving teams accept transfers against both bed versions and the same request revision. Every closed movement has a unique ledger record and rate windows. Corrections require independent clinician review and append to the event history. Phase 7 now requires the discharge workflow before departure.

**Phase 7 implementation.** The stay remains admitted during discharge planning and clinical sign-off. A separate stage records planning, review and signature. Only departure closes the bed interval. Finance records an independent settlement event after reconciling the facility account. Medication orders carry immutable administration events and reserve stock before dispensing. Returns reference issues. Posted charges use the occupancy interval ID or dispensing event ID as the source. Signed discharge summaries are patient-only after release. The follow-up list keeps contact work open until both the review appointment outcome and any pending result communications are recorded. A new corrected result reopens its review.

**Admission lifecycle:** requested → accepted → admitted → discharge planned → clinically discharged → departed. Withdraw or decline before admission with a reason. Capture onward transfer, self-discharge and death as distinct dispositions with locally reviewed documentation, notification rules and restricted release. A transfer between wards is a movement within the same stay.

**Bed lifecycle:** available → held → occupied → cleaning → available. An out-of-service bed is blocked. Holds have an owner and explicit expiry checked at transaction time. Never depend on eventual database deletion for availability. No automated timeout releases an occupied bed.

| Command | Authoritative checks and atomic effects |
|---|---|
| Request admission | Link OPD, emergency, external referral or direct admission. Carry demographics by reference, reason, accountable admitting team and pending work. No bed or rent implied. |
| Accept and allocate | Verify patient identity and receiving team, resource suitability under hospital policy and valid hold. Claim bed and patient admission lock. Create stay ID, first movement, account link and handover in one transaction. A waitlisted patient has no fictitious bed. |
| Transfer | Read patient, stay, both bed versions and accepting team. Close source interval, open destination interval at the same instant, point admission to target and move source to cleaning. On failure the patient remains in the original bed. |
| Shift handover | Record sending and accepting staff, outstanding orders, care plan, next observations, medication tasks and unresolved alerts. Keep responsibility with the sending team until explicit acceptance or named escalation. |
| Plan discharge | Gather diagnoses, procedures, hospital course, medication reconciliation, open orders, destination, follow-up and patient instructions. Assign every pending result to a reviewer and backup. Preview expected charges independently. |
| Sign discharge | Authorised clinician reviews and signs a versioned summary with attending, dates, disposition, hospital course, investigations, condition at discharge, reconciled medicines, pending tests, follow-up details, contact instructions and referenced documents. Record recipient and release separately. |
| Record departure | Capture actual departure time, end occupancy and active bed charge interval, clear the active admission claim and move the bed to cleaning. Confirm planned orders are reconciled. Keep follow-up tasks and account open until individually resolved. |
| Close account | Reconcile source events, charges, deposits, invoices and outstanding payer responsibilities. Keep financial closure distinct from clinical discharge. |

A ward list shows occupied, held, available, cleaning and blocked beds with last update. The staff-only detail view shows the patient and responsible team, latest observation time, pending tasks, new reports and transfer status. A TV never shows this census. Correct misrecorded admissions or movements with reviewed compensating events. Never overwrite history or free a bed now occupied by someone else.

**Occupancy calculation.** Use non-overlapping half-open intervals from actual movements. Split by effective tariff and facility billing window. Agree on hourly versus daily rounding, transfer-day pricing, leave, inclusions and caps before any automatic posting. For an hourly fixture, 09:00–11:00 at ₹100/hour and 11:00–14:00 at ₹200/hour cost ₹800 together. Retrying the transfer or window close must not double-charge 11:00. Count occupied bed minutes divided by available staffed bed minutes for occupancy. Exclude blocked intervals from capacity and flag missing movements.

## Ward care, medicines and transition home

- **Nursing and rounds.** Record timed observations, intake/output, assessments, care tasks, progress notes and consultant reviews with author and amendments. Every task has an assignee or duty pool, due time, status and escalation. Store longitudinal observations independently of documents.
- **Medication workflow.** Separate prescription or inpatient order, pharmacy verification, dispensing, scheduled administration and actual administration. Keep order version, patient, medicine, dose, route, timing, administering user, timestamp and any hold, refusal or omission reason. Stop superseded future tasks, preserve historical administration and reconcile held or changed orders during transfer and discharge. No schedule implies a dose was given.
- **Inventory.** Trace batches, expiry, unit conversion, receipts, issues, ward transfers, returns and wastage with append-only movements. Reserve stock transactionally and prevent unintended negative balances. Link a return to dispensing and any corresponding finance correction. Require a pharmacy-led validation before live use.
- **Discharge and PHR.** Print or share authorised discharge summaries, prescriptions, instructions, invoices, receipts and follow-up appointments. Results finalised after departure go to a named owner. Record review, patient communication and any corrected release. Preserve patient and proxy limits for each document.
- **Emergency and advanced units.** Design a separate rapid-registration pathway, temporary identifiers, handover, locally approved triage, reassessment and disposition. Emergency care must not join a routine token queue. Theatre, intensive care, maternity, blood bank, device feeds and specialist unit requirements each need independent scope, staffing, risk review and acceptance exercises before use.

Suggested scoped API families are `/api/v2/orders`, `/results`, `/accounts`, `/admissions`, `/beds`, `/ward-tasks` and `/medication-events` under the same prefix. Use explicit commands such as `POST /api/v2/admissions/{id}/transfer` with source, target, expected versions, receiving assignment and request ID. Never implement unrestricted status updates. For external integration consider [FHIR Encounter](https://hl7.org/fhir/R4/encounter.html), [ServiceRequest](https://hl7.org/fhir/R4/servicerequest.html) and [DiagnosticReport](https://hl7.org/fhir/R4/diagnosticreport.html) at the adapter boundary.
