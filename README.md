# AsyncEHR

**Mobile-first electronic health records (EHR) and personal health records (PHR) for multispecialty care.** Built with React, FastAPI and Cloud Firestore, AsyncEHR connects the front desk, clinical teams and patients. A patient can book a doctor, follow their queue position and see released results from the same portal.

**[Visit the live AsyncEHR portfolio website ↗](https://healthcare.asyncbros.in/)**

Select **Take a product tour** to follow a fictional patient from booking and check-in through clinical documentation, billing and follow-up. No sign-in is required for the tour.

[Care workflows](#eight-phases-of-care) · [Recent releases](#recent-releases) · [Run the demo](#run-the-demo) · [See AI in action](#ai-voice-and-chart-review) · [Architecture](#architecture) · [Verification](#verification)

> **Release 15.5** · The outpatient platform supports a supervised clinic pilot. Inpatient and specialist hospital services remain separately gated pending facility acceptance. The [release runbook](system%20design/31-stabilisation.md) covers operating limits, offline recovery, monitoring and rollback.

![AsyncEHR illustrated demo. Two of five sittings are complete. The patient has paid ₹1,500, with ₹3,500 remaining on the plan and ₹500 currently due.](docs/visit.svg)

## Recent releases

| Phase | What changed |
| --- | --- |
| [9 · Handover](system%20design/24-workflow.md) | Patients can follow a request. Clinical teams can identify overdue work and hand over responsibility with an audit trail. |
| [10 · Registration](system%20design/25-registration.md) | Reception can distinguish people sharing a phone, scan a card, rehearse a migration and reconcile paper arrivals. |
| [11 · Continuity](system%20design/26-visit-summary.md) | Patients see their next steps in English or Hindi. Clinicians can track care goals across visits. |
| [12 · Reconciliation](system%20design/27-reconciliation.md) | Finance can trace services to charges, review exceptions and revisit changes after closing. |
| [13 · Pilot review](system%20design/28-pilot.md) | Organisation owners compare partner adoption and operating costs on demand. |
| [14 · Partner exchange](system%20design/29-interoperability.md) | Teams exchange permissioned files with acknowledgements, duplicate checks and corrections. External transport and ABDM integration remain separate work. |
| [15 · Clinical quality](system%20design/30-clinical-quality.md) | Specialty leads review template versions and score authorised dictation samples locally by language. |
| [15.5 · Operations](system%20design/31-stabilisation.md) | Owners record setup checks, assign incidents and reconcile external subscription payments separately from patient billing. Operators can verify encrypted backups offline. |

## One patient, two balances

Mira has finished two visits in a five-visit restoration plan. The clinic estimated **₹5,000**, invoiced **₹2,000** for the first two visits and received **₹1,500**. What should the receptionist collect?

**₹500 is due on issued invoices.** The remaining **₹3,500** on the plan includes work the clinic has yet to invoice. Keeping those numbers separate lets the patient plan ahead without mistaking future treatment costs for an overdue bill.

This example comes from the [fictional demo](backend/demo.py). Follow the calculation from the [billing ledger](backend/billing/ledger.py) through the [treatment progress service](backend/clinical/progress.py) to the [shared React view](frontend/src/treatment/Progress.jsx).

## Eight phases of care

The walkthroughs use two fictional clinics to show single-chair care, parallel consultations and hospital operations. Select a phase to see its setup, staff roles and recovery steps.

| Phase and walkthrough | What the team can do | Tests |
| --- | --- | --- |
| **[1 · Team and services](ORGANISATION.md#phase-1--team-and-services)** | Configure facilities, departments, rooms, specialties and services. Invite doctors, record credentials, delegate setup by site and schedule duties and leave with conflict checks. | [Directory](tests/test_facilities.py) |
| **[2 · Parallel outpatient care](ORGANISATION.md#phase-2--parallel-outpatient-care)** | Publish availability by doctor and service. Reserve rooms and shared equipment with setup and cleanup time. Run independent queues, transfer tickets and resume unfinished documentation. | [Scheduling](tests/test_outpatient.py) |
| **[3 · Waiting room and patient queue](ORGANISATION.md#phase-3--waiting-room-and-patient-queue)** | Print and recall tokens. Pair a room-specific TV with English or Hindi display and optional sound. Patients see their own position and people ahead. Screens hide identities and clear stale data. | [API](tests/test_display.py) · [TV](frontend/tests/display.test.js) |
| **[4 · Specialty encounters and nursing intake](ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake)** | Publish versioned general medicine and dental forms. Record vitals, flag readings, escalate concerns and reconcile medicines. Sign prescriptions, refer to a colleague, review return reports and release selected summaries. | [Encounters](tests/test_clinical_phase.py) |
| **[5 · Diagnostics and billing](ORGANISATION.md#phase-5--diagnostics-and-billing)** | Track specimens and recollection, book scanners, verify reports and reopen review after corrections. Apply versioned tariffs, post charges for performed services, issue invoices, allocate deposits, refund payments and reconcile tills. | [Operations](tests/test_operations.py) |
| **[6 · Inpatient foundation](ORGANISATION.md#phase-6--inpatient-foundation)** | Manage admission requests, ward census, timed bed holds, accepted transfers, shift handovers and cleaning. Inspect occupancy, rate changes and the cost of each stay. | [Wards](tests/test_wards.py) |
| **[7 · Inpatient continuity](ORGANISATION.md#phase-7--inpatient-continuity)** | Chart rounds, fluid balance and nursing tasks. Track pharmacy batches, dispensing, dose outcomes, returns and waste. Sign and release discharge summaries, settle charges at departure and assign follow-up for pending results. | [Continuity](tests/test_inpatient_continuity.py) |
| **[8 · Partner modules](ORGANISATION.md#phase-8--partner-modules)** | Rehearse ten services with separate role grants, activity histories and intake controls. Managers can pause new work in one service while staff finish open cases. | [Integration scenarios](tests/test_expansion.py) |

The authenticated workspaces share a compact clinic header and role-specific navigation. Use the left sidebar on desktop or the menu on a phone. Sign out from the profile. The public waiting-room screen is separate.

### Inside the hospital simulation

| Service | What to try with fictional records |
| --- | --- |
| **Emergency** | Start with a temporary ID outside the outpatient queue. Record triage, reassessment, handover and disposition, then reconcile an admission or document an unidentified departure. |
| **Specialty consults** | Select paediatrics, obstetrics and gynaecology, orthopaedics, ophthalmology, ENT, dermatology, cardiology or mental health. Keep private findings separate from the signed patient summary. |
| **Referral network** | Record permission, route a request to a liaison, accept or redirect it, then review the returned report. |
| **Operating theatre** | Reserve staff and a room, record preparation and time-out, complete the operation, hand over from recovery and confirm cleaning. |
| **Intensive care** | Allocate a station, record a monitoring plan and review deadline, then complete a step-down handover. |
| **Maternity** | Track an episode through delivery and postnatal review. Link each newborn entry to a unique band identifier. |
| **Blood bank** | Trace a unit from quarantine through independent checks, reservation, issue, bedside receipt and final outcome. |
| **Insurance** | Reserve the payer share of an invoice, record a denial or appeal and reconcile remittances against an open till. |
| **Device readings** | Stage a simulated monitor message, verify the stay and chart, then file or reject the reading. Duplicate messages are rejected. |
| **Record exchange** | Record permission, review an incoming summary or prepare an outgoing one, then match its acknowledgement or revoke the exchange. |

Partner responses and payments are recorded locally. The device and exchange adapters use versioned JSON examples. [Review service boundaries and recovery exercises](system%20design/19-partner-modules.md).

## Inside a clinic day

| Role | What they can do |
| --- | --- |
| **Reception** | Register a walk-in with a name and mobile number, resolve ambiguous chart matches, prioritise the queue and reschedule appointments. |
| **Dentist** | Open the chart with **Start visit**, review history, mark findings on a 32-tooth chart, adapt a treatment template and sign a printable prescription. |
| **Pharmacist** | Fill signed prescriptions, sell by batch and expiry, print bills, take returns, order from suppliers and keep the Schedule H1 register. |
| **Patient** | Book a published slot, follow shared treatment progress, view released records and upload a report against an open request. Private notes stay separate from the clinic chart. |
| **Organisation owner** | Create clinic workspaces, manage subscription status, invite clinical and operational staff, and revoke access. |

The default clinic uses one chair. The second demo clinic has a dentist and general doctor working in parallel. Scheduling uses India Standard Time, contact numbers use Indian mobile formats, and the ledger stores money in integer paise. Subscription controls manage access. Payment collection for software subscriptions is outside the pilot.

## Pending actions and shared history

Open **Pending actions** in the sidebar or mobile menu to see the work available to your role. Filter by urgency, due date or team, search the loaded items and open the relevant workflow. The list shows when it was fetched. Refresh for updates or load earlier pages on demand. Closing the list never completes work.

- Staff see assigned work across reception, nursing, consultations, diagnostics, finance and enabled hospital services. A clinician can offer time-limited cover for a result. The recipient accepts or declines it. Follow-up remains open until completed. A referring clinician can reroute an unaccepted referral to another eligible clinician with a recorded reason.
- Patients see requested uploads, appointments, shared next steps and treatment progress within their portal permissions. Organisation admins see subscription reviews and the selected clinic’s onboarding tasks.
- Treating clinicians can open **Medical history** from the queue, ward or linked hospital case. Search the patient’s hospital timeline by clinician, specialty, date or complaint. Signed records belong to the chart across doctors in the same tenant. Private drafts, author-only entries and other organisations’ charts stay separate. A phone number alone never grants history access.

The [portfolio tour](frontend/src/site/Tour.jsx) includes a twelve-step tour with fictional examples. The [feature list](frontend/src/site/features.js) on the same page is grouped by team. Update it when a feature is released, and mark pilots as pilots. Hospital pilots still require the relevant rollout gates.

## Clinic and hospital feature management

The organisation owner selects a clinic at **/admin → Features** to configure Clinic, Multispecialty or Hospital access. Each package is versioned. Owners can grant time-limited add-ons, exclude specific facilities, set doctor and facility limits, and cap monthly AI requests. A role preview explains who could use each feature. Clinical permissions, active duties and hospital rollout approvals are checked separately.

A change preview counts open work without displaying patient details. Applying a revision requires recent owner authentication, the clinic code, a reference and a reason. A pause on new intake requires another owner’s approval. Existing orders, admissions and patient records retain their authorised completion and access paths.

[Operator guide](ORGANISATION.md#feature-access) · [Policy and downgrade design](system%20design/22-clinic-feature-controls.md)

## AI voice and chart review

During a consultation, the dentist can dictate a note, check the resulting draft and review suggestions alongside the patient's history. The dentist decides what goes into the signed record.

> **Fictional dictation**
>
> “Chief complaint, tooth pain for two days. Examination, sensitivity to cold. Follow up in one week.”

If the dentist has already entered the chief complaint, AsyncEHR keeps it. The draft can fill **Examination** with “sensitivity to cold” and **Follow-up** with “Follow up in one week.” The dentist can compare the draft with the transcript or undo the entire change.

| Step | What happens |
| --- | --- |
| **1 · Capture** | Tap **Voice & AI** to record with a waveform and timer. **Stop** sends the recording to AI speech recognition. **Cancel** discards it. The dentist can also submit a typed note. |
| **2 · Auto-fill** | The server requests structured fields from the AI service, checks proposed text against the transcript and flags omissions. Only blank fields are filled. |
| **3 · Review the chart** | With chart review enabled, the app automatically considers the current draft, tooth findings, allergies, medications, prior visits, prescriptions, corrections and written report notes. |
| **4 · Choose orders** | Medicine, laboratory and imaging suggestions appear with reasons and source labels. Each requires **+ Add**. The dentist selects the product, edits directions and signs the final prescription. A category can be empty. |

**Try it locally.** Follow the [demo setup](#run-the-demo) and [voice configuration guide](VOICE.md#ai-chart-review-in-the-local-demo), then open Mira Example’s consultation. For a walkthrough without an API key or microphone, use the [simulated recording workflow](VOICE.md#recording-and-suggestions).

**Explore the implementation** · [Recording and review](frontend/src/clinical/VoiceNote.jsx) · [Transcript checks](backend/clinical/dictation.py) · [Chart context and suggestions](backend/clinical/chart_review.py) · [Consent and access tests](tests/test_continuity.py)

## Architecture

React 19 and FastAPI share one HTTPS origin. FastAPI serves the compiled web app, authenticates each request and scopes database operations to the selected clinic. The browser has no direct Firestore connection.

```mermaid
flowchart LR
    A["Clinic desk"] --> API
    B["Doctor and nursing workspaces"] --> API
    C["Patient portal"] --> API
    D["Owner console"] --> API
    E["Queue display"] --> API
    G["Diagnostics and billing"] --> API
    API["FastAPI"] -->|Cloud Run deployment| DB[("Firestore")]
    H["Wards, pharmacy and partner modules"] -->|Scoped pilot| API
    API -->|Local demo| SQL[("SQLite")]
    API -.->|Audio| STT["AI speech recognition"]
    API -.->|Draft extraction and chart review| AI["AI chart review"]
    S["Private reminder service"] --> DB
    S --> F["Firebase Cloud Messaging"]
```

### Engineering decisions

| Problem | Implementation | Evidence |
| --- | --- | --- |
| Two visits need the same scanner or room | The calendar reserves the patient, practitioner, room and equipment over the required time interval. | [Resource reservations](backend/scheduling/calendar.py) |
| A waiting-room TV is visible to everyone | A paired device receives a limited queue view. The display clears expired data and supports revocation. | [Display API](backend/api/displays.py) · [Queue visibility](backend/scheduling/visibility.py) |
| A hospital worklist grows over time | The app loads summaries on demand in pages of up to 32 entries. Filtering runs on the current page, and details load when opened. | [Paged indexes](backend/operations/common.py) · [Hospital workspace](frontend/src/expansion/Hospital.jsx) |
| A chart changes while AI is processing it | FastAPI checks the dentist session and patient permission before sending and again before returning the result. A changed chart revision invalidates the review. | [Voice API](backend/api/voice.py) · [Draft state](frontend/src/clinical/ChartAssistant.jsx) |
| Two staff members act on the same queue | Transactions check the current revision. Request IDs distinguish retries from a different command reusing the same ID. | [Queue](backend/scheduling/queue.py) · [Concurrency tests](tests/test_clinic.py) |
| Typing a medicine name could trigger repeated reads | The browser indexes active catalogue entries in memory. A version check avoids resending an unchanged catalogue. | [Search](frontend/src/clinical/search.js) · [Catalogue API](backend/clinical/service.py) |
| A patient needs different instructions from the clinic default | The dentist edits a copy of the preset. Signing captures the selected medicines, directions, investigations and follow-up details in a document. | [Prescription editor](frontend/src/clinical/Prescription.jsx) · [Document generation](backend/clinical/records.py) |
| Several clinics share one deployment | Each clinic has a separate record namespace and session cookies. Owner credentials are kept separate from clinical accounts. | [Tenant routing](backend/infrastructure/tenants.py) · [Isolation tests](tests/test_organisation.py) |
| Opening a dashboard could incur unused reads | Staff select a report and date range before fetching. A timestamp makes the age of previously fetched results visible. | [KPI dashboard](frontend/src/analytics/Dashboard.jsx) |
| A phone may temporarily lose connectivity | The service worker caches the application shell. Clinical work requires a connection, and API responses use `no-store`. | [Service worker](frontend/public/sw.js) · [HTTP controls](backend/main.py) |

**Performance check.** The [search benchmark](frontend/tests/search.test.js) runs **1,000 lookups across 10,000 synthetic medicine variants** and fails if a lookup calls `fetch`. One local run recorded **1.39 ms p95** and **zero network calls**. This measures in-memory lookup time on a development machine. Initial catalogue loading and page rendering are outside the measurement.

## Run the demo

Use **Python 3.13**, **Node.js 24** and **npm**. These PowerShell commands start the app on loopback with seeded SQLite data. The core walkthrough needs no Google Cloud account or AI key.

```powershell
git clone https://github.com/Deviprasadsinghsamant/AsyncEHR.git
cd AsyncEHR
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\Start-Demo.ps1
```

**Local demo accounts only** · Use fictional information. Leave the authenticator field empty for these seeded accounts.

| Workspace | Login | Demo password |
| --- | --- | --- |
| [Clinic desk](http://127.0.0.1:8766/desk) and [dentist workspace](http://127.0.0.1:8766/care) | `9000000000` | `demo-visit-only` |
| [Waiting-room TV](http://127.0.0.1:8766/c/org-000000000002/display) · [Phase 3 walkthrough](ORGANISATION.md#phase-3--waiting-room-and-patient-queue) | Approve the code in [Team & services](http://127.0.0.1:8766/c/org-000000000002/desk/settings) as `9000000000` | `demo-visit-only` on the administrator's device |
| [Two-room outpatient desk](http://127.0.0.1:8766/c/org-000000000002/desk) · Reception, dentist, general doctor | `9000000001`, `9000000000`, `9000000088` | `demo-visit-only` |
| [Nursing intake](http://127.0.0.1:8766/c/org-000000000002/nursing) · [Phase 4 walkthrough](ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake) | `9000000077` | `demo-visit-only` |
| [Diagnostics](http://127.0.0.1:8766/c/org-000000000002/diagnostics) · Lab, imaging, verification | `9000000061`, `9000000062`, `9000000063` | `demo-visit-only` |
| [Billing](http://127.0.0.1:8766/c/org-000000000002/billing) · Cashier, supervisor · [Phase 5 walkthrough](ORGANISATION.md#phase-5--diagnostics-and-billing) | `9000000064`, `9000000065` | `demo-visit-only` |
| [Pharmacy](http://127.0.0.1:8766/c/org-000000000002/pharmacy) · Pharmacist · [Pharmacy guide](system%20design/36-pharmacy.md) · [Inpatient walkthrough](ORGANISATION.md#phase-7--inpatient-continuity) | `9000000066` | `demo-visit-only` |
| [Housekeeping](http://127.0.0.1:8766/c/org-000000000002/housekeeping) · Supervisor, manager · [Housekeeping guide](system%20design/37-housekeeping.md) | `9000000067`, `9000000000` | `demo-visit-only` |
| [Staff rosters](http://127.0.0.1:8766/c/org-000000000002/roster) · Manager, roster lead, nurse · [Roster guide](system%20design/39-staff-rosters.md) | `9000000000`, `9000000077`, `9000000078` | `demo-visit-only` |
| [Whole clinic](http://127.0.0.1:8766/c/org-000000000002/desk) · Manager: queue, bookings, patients, billing, reports, team and settings · [Small clinics guide](system%20design/38-one-person-several-jobs.md) | `9000000068` | `demo-visit-only` |
| [Hospital services](http://127.0.0.1:8766/c/org-000000000002/hospital) · Doctor, nurse, manager · [Phase 8 simulation](system%20design/19-partner-modules.md) | `9000000088`, `9000000077`, `9000000000` | `demo-visit-only` |
| [Ward census](http://127.0.0.1:8766/c/org-000000000002/wards) · Doctor, two nurses · [Phase 6 simulation](ORGANISATION.md#phase-6--inpatient-foundation) | `9000000088`, `9000000077`, `9000000078` | `demo-visit-only` |
| [Two-room patient booking](http://127.0.0.1:8766/c/org-000000000002/portal) | `demo-patient` | `demo-visit-only` |
| [Team and services](http://127.0.0.1:8766/desk/settings) · [Phase 1 setup guide](ORGANISATION.md#phase-1--team-and-services) | `9000000000` | `demo-visit-only` |
| [Second doctor’s assigned duties](http://127.0.0.1:8766/desk/settings) | `9000000088` | `demo-visit-only` |
| [Patient portal](http://127.0.0.1:8766/portal) | `demo-patient` | `demo-visit-only` |
| [Organisation console](http://127.0.0.1:8766/admin) | `9000000099` | `demo-owner-only` |

### Three-minute walkthrough · Dental clinic

1. **Start with the patient.** Open **Progress** in the patient portal. Compare the next appointment, plan balance and current invoice balance.
2. **Switch to the dentist.** Search for `9000000119` and open **Mira Example**. Compare **Progress** with the patient view, then open **Consultation** and select a tooth.
3. **Visit reception.** Open **Queue** and resume the active visit. Return the patient to the queue to free the chair, then choose **Start visit** on another fictional patient.

### Follow one patient across teams · Two-room clinic

Use separate browser profiles for reception, the doctor and the patient. Use the **two-room** links in the account table above.

1. **Check in.** At reception, add Mira Example (`9000000119`) to **General consultation** and print the token. Open **My queue** in the patient portal. Optionally [pair a TV](ORGANISATION.md#pair-a-tv) to compare the public and personal views.
2. **Start the visit.** Sign in as the general doctor, choose **Start visit**, then order a fictional lab test or scan under **Tests → Facility services**. Review and sign the visit.
3. **Follow the order.** Use the [diagnostics walkthrough](ORGANISATION.md#phase-5--diagnostics-and-billing) to move the order through performance, verification and clinician review. Release the report, then check the portal and the pending charge in Billing.
4. **Explore hospital care.** Try [a ward admission](ORGANISATION.md#phase-6--inpatient-foundation) or open **Hospital services → Emergency → Rapid intake**. Check that the emergency arrival stays off the routine queue.

Demo changes persist in `data/demo.sqlite3`. Stop the server with `Ctrl+C`. The separate `Start-Clinic.ps1` launcher connects to live Firestore and is for authorised operators only.

## Verification

Run from the repository root after setup.

```powershell
npm.cmd --prefix frontend test
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ruff check backend tests deploy --select F,I
```

The [API suites](tests) cover conflicting bookings, duplicate requests, clinic boundaries, report permissions, billing corrections, signed documents and session revocation. Each [phase](#eight-phases-of-care) links to its focused tests. For example, run `.\.venv\Scripts\python.exe -m unittest -q tests.test_expansion` for the four Phase 8 integration scenarios.

For the [Firestore emulator suites](tests/emulator_tests.py), install Java and the Firebase Firestore emulator JAR, then run `.\.venv\Scripts\python.exe -m tests.emulator_tests`. Add `--phases` for the focused suites or `--load` for the two-room traffic exercise. The [release review](system%20design/20-production-review.md) includes the measured read counts and lower-read queue settings. Repeat under real site conditions before increasing capacity.

Firestore does not keep the order of entries within a record, and the local database does. Run `.\.venv\Scripts\python.exe -m tests.shuffled 1` to repeat the API tests with the order mixed up. A different number mixes it differently.

## Project guide

| Area | Start here |
| --- | --- |
| Product and decisions | [System design](system%20design/README.md) · [Clinical walkthrough](WORKFLOWS.md) · [Clinic onboarding](ORGANISATION.md) |
| B2B feature controls | [Per-clinic modules, safe plan changes and rollout](system%20design/22-clinic-feature-controls.md) |
| Product direction | [90-day pilot and one-year roadmap](system%20design/21-product-roadmap.md) |
| Multispecialty pilot | [Multispecialty and hospital review](system%20design/13-hospital-review.md) · [Implementation roadmap](system%20design/18-implementation-plan.md) |
| Care workflows | [Scheduling](backend/scheduling) · [Diagnostics](backend/operations) · [Billing](backend/billing) · [Inpatient care](backend/wards) · [Partner services](backend/expansion) |
| Staff interfaces | [Waiting-room display](frontend/src/display) · [Diagnostics and finance](frontend/src/operations) · [Wards](frontend/src/wards) · [Pharmacy](frontend/src/pharmacy) · [Housekeeping](frontend/src/housekeeping) · [Staff rosters](frontend/src/roster) · [Hospital services](frontend/src/expansion) |
| Web application | [React entry](frontend/src/main.jsx) · [Desk](frontend/src/desk) · [Clinical workspace](frontend/src/clinical) · [Patient portal](frontend/src/portal) · [Shared components](frontend/src/shared) |
| Backend | [FastAPI routes](backend/api) · [Authentication](backend/auth) · [Storage](backend/infrastructure/storage.py) · [Report requests](backend/documents) · [Reminders](backend/notifications) |
| Deployment | [Cloud Run](DEPLOYMENT.md) · [Phone access](PHONE-ACCESS.md) · [Recovery](OPERATIONS.md) · [Release scripts](deploy) |

Rebuild with `npm.cmd --prefix frontend run build` after changing React, CSS or PWA assets. The generated `frontend/dist` directory stays out of version control.

### Clinical and privacy boundaries

This repository documents a pilot. Review the [release checklist](DEPLOYMENT.md#before-real-patient-use) before handling real patient data. Keep credentials, patient records and production screenshots out of Git and issue reports.

AI processing requires an authorised clinician session and recorded patient permission for the selected scope. The server attempts to mask identifiers in text, but recordings and free text can still identify a person. Chart review excludes billing data, private portal notes, images and PDF contents. If the history exceeds 60 clinical documents or the review payload exceeds 40,000 bytes, the app asks for manual review.

Production keeps the API key in Google Secret Manager. See [deployment and key rotation](VOICE.md#live-setup) and [usage limits](VOICE.md#usage-and-limits). The [medicine reference set](catalogue/README.md) requires local review before activation.
