# AsyncEHR

**Mobile-first healthcare software for clinics and hospital outpatient teams, built with React, FastAPI and Cloud Firestore.** AsyncEHR connects the clinic’s electronic health record (EHR) with a patient-controlled personal health record (PHR). The first pilot follows a dental practice from check-in through treatment and follow-up.

**[Visit the live AsyncEHR portfolio website ↗](https://asyncclinic-phones-136071908493.asia-south1.run.app/)**

Select **Take a product tour** to follow a fictional patient from booking and check-in through clinical documentation, billing and follow-up. No sign-in is required for the tour.

[Try the local demo](#run-the-demo) · [See Groq in action](#groq-voice-and-chart-review) · [Explore the architecture](#architecture) · [Inspect the tests](#verification) · [Read the design notes](system%20design/README.md)

![AsyncEHR illustrated demo. Two of five sittings are complete. The patient has paid ₹1,500, with ₹3,500 remaining on the plan and ₹500 currently due.](docs/visit.svg)

## One patient, two balances

Mira has finished two visits in a five-visit restoration plan. The clinic estimated **₹5,000**, invoiced **₹2,000** for the first two visits and received **₹1,500**. What should the receptionist collect?

**₹500 is due on issued invoices.** The remaining **₹3,500** on the plan includes work the clinic has yet to invoice. Keeping those numbers separate lets the patient plan ahead without mistaking future treatment costs for an overdue bill.

This example comes from the [fictional demo](backend/demo.py). Follow the calculation from the [billing ledger](backend/billing/ledger.py) through the [treatment progress service](backend/clinical/progress.py) to the [shared React view](frontend/src/treatment/Progress.jsx).

## Inside a clinic day

| Role | What they can do |
| --- | --- |
| **Reception** | Register a walk-in with a name and mobile number, resolve ambiguous chart matches, prioritise the queue and reschedule appointments. |
| **Dentist** | Open the chart with **Start visit**, review history, mark findings on a 32-tooth chart, adapt a treatment template and sign a printable prescription. |
| **Patient** | Book a published slot, follow shared treatment progress, view released records and upload a report against an open request. Private notes stay separate from the clinic chart. |
| **Organisation owner** | Create clinic workspaces, manage subscription status, invite dentists and receptionists, and revoke staff access. |

The pilot defaults to one chair. [Parallel outpatient care](ORGANISATION.md#phase-2--parallel-outpatient-care) adds provider calendars, room and equipment reservations, independent queues and private encounter drafts. [Phase 4](ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake) adds scoped nursing intake, versioned general medicine and dental forms, signed prescriptions, clinician referrals and selective patient summaries. [Phase 5](ORGANISATION.md#phase-5--diagnostics-and-billing) connects diagnostic worklists and verified results to performance-based charges, deposits and shift reconciliation. [Phase 6](ORGANISATION.md#phase-6--inpatient-foundation) adds a local inpatient simulation with a mobile ward census, timed bed holds, accepted transfers, shift handovers and occupancy estimates. [Phase 7](ORGANISATION.md#phase-7--inpatient-continuity) connects bedside tasks, rounds, medication administration, stock movements, patient-only discharge documents, result follow-up and settlement in the local simulation. Scheduling uses India Standard Time, contact numbers use Indian mobile formats, and the ledger stores money in integer paise. Subscription controls manage access. Payment collection for software subscriptions is outside the pilot.

## Groq voice and chart review

During a consultation, the dentist can dictate a note, check the resulting draft and review suggestions alongside the patient's history. The dentist decides what goes into the signed record.

> **Fictional dictation**
>
> “Chief complaint, tooth pain for two days. Examination, sensitivity to cold. Follow up in one week.”

If the dentist has already entered the chief complaint, AsyncEHR keeps it. The draft can fill **Examination** with “sensitivity to cold” and **Follow-up** with “Follow up in one week.” The dentist can compare the draft with the transcript or undo the entire change.

| Step | What happens |
| --- | --- |
| **1 · Capture** | Tap **Voice & AI** to record with a waveform and timer. **Stop** sends the recording to Groq Whisper. **Cancel** discards it. The dentist can also submit a typed note. |
| **2 · Auto-fill** | The server requests structured fields from GPT-OSS 20B, checks proposed text against the transcript and flags omissions. Only blank fields are filled. |
| **3 · Review the chart** | With chart review enabled, the app automatically considers the current draft, tooth findings, allergies, medications, prior visits, prescriptions, corrections and written report notes. |
| **4 · Choose orders** | Medicine, laboratory and imaging suggestions appear with reasons and source labels. Each requires **+ Add**. The dentist selects the product, edits directions and signs the final prescription. A category can be empty. |

**Try it locally.** Follow the [demo setup](#run-the-demo) and [voice configuration guide](VOICE.md#groq-chart-review-in-the-local-demo), then open Mira Example’s consultation. For a walkthrough without an API key or microphone, use the [simulated recording workflow](VOICE.md#recording-and-suggestions).

**Explore the implementation** · [Recording and review](frontend/src/clinical/VoiceNote.jsx) · [Transcript checks](backend/clinical/dictation.py) · [Chart context and suggestions](backend/clinical/chart_review.py) · [Consent and access tests](tests/test_continuity.py)

## Architecture

React 19 and FastAPI share one HTTPS origin. FastAPI serves the compiled web app, authenticates each request and scopes database operations to the selected clinic. The browser has no direct Firestore connection.

```mermaid
flowchart LR
    A["Clinic desk"] --> API
    B["Dentist workspace"] --> API
    C["Patient portal"] --> API
    D["Owner console"] --> API
    API["FastAPI on Cloud Run"] --> DB[("Firestore")]
    API -->|Local demo| SQL[("SQLite")]
    API -.->|Audio| STT["Groq Whisper"]
    API -.->|Draft extraction and chart review| AI["Groq GPT-OSS 20B"]
    S["Private reminder service"] --> DB
    S --> F["Firebase Cloud Messaging"]
```

### Engineering decisions

| Problem | Implementation | Evidence |
| --- | --- | --- |
| A chart changes while Groq is processing it | FastAPI checks the dentist session and patient permission before sending and again before returning the result. A changed chart revision invalidates the review. | [Voice API](backend/api/voice.py) · [Draft state](frontend/src/clinical/ChartAssistant.jsx) |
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
| [Pharmacy](http://127.0.0.1:8766/c/org-000000000002/pharmacy) · Pharmacist · [Inpatient walkthrough](ORGANISATION.md#phase-7--inpatient-continuity) | `9000000066` | `demo-visit-only` |
| [Hospital services](http://127.0.0.1:8766/c/org-000000000002/hospital) · Doctor, nurse, manager · [Phase 8 simulation](system%20design/19-partner-modules.md) | `9000000088`, `9000000077`, `9000000000` | `demo-visit-only` |
| [Ward census](http://127.0.0.1:8766/c/org-000000000002/wards) · Doctor, two nurses · [Phase 6 simulation](ORGANISATION.md#phase-6--inpatient-foundation) | `9000000088`, `9000000077`, `9000000078` | `demo-visit-only` |
| [Two-room patient booking](http://127.0.0.1:8766/c/org-000000000002/portal) | `demo-patient` | `demo-visit-only` |
| [Team and services](http://127.0.0.1:8766/desk/settings) · [Phase 1 setup guide](ORGANISATION.md#phase-1--team-and-services) | `9000000000` | `demo-visit-only` |
| [Second doctor’s assigned duties](http://127.0.0.1:8766/desk/settings) | `9000000088` | `demo-visit-only` |
| [Patient portal](http://127.0.0.1:8766/portal) | `demo-patient` | `demo-visit-only` |
| [Organisation console](http://127.0.0.1:8766/admin) | `9000000099` | `demo-owner-only` |

### Three-minute walkthrough

1. **Start with the patient.** Open **Progress** in the patient portal. Compare the next appointment, plan balance and current invoice balance.
2. **Switch to the dentist.** Search for `9000000119` and open **Mira Example**. Compare **Progress** with the patient view, then open **Consultation** and select a tooth.
3. **Visit reception.** Open **Queue** and resume the active visit. Return the patient to the queue to free the chair, then choose **Start visit** on another fictional patient.

Demo changes persist in `data/demo.sqlite3`. Stop the server with `Ctrl+C`. The separate `Start-Clinic.ps1` launcher connects to live Firestore and is for authorised operators only.

## Verification

Run from the repository root after setup.

```powershell
npm.cmd --prefix frontend test
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ruff check backend tests deploy --select F,I
```

The [API suites](tests) cover conflicting bookings, duplicate requests, clinic boundaries, report permissions, billing corrections, signed documents and session revocation. To run the same workflows against disposable Firestore storage, install Java and the Firebase Firestore emulator JAR, then run `.\.venv\Scripts\python.exe -m tests.emulator_tests`.

## Project guide

| Area | Start here |
| --- | --- |
| Product and decisions | [System design](system%20design/README.md) · [Clinical walkthrough](WORKFLOWS.md) · [Clinic onboarding](ORGANISATION.md) |
| Multispecialty pilot | [Multispecialty and hospital review](system%20design/13-hospital-review.md) · [Implementation roadmap](system%20design/18-implementation-plan.md) |
| Web application | [React entry](frontend/src/main.jsx) · [Desk](frontend/src/desk) · [Clinical workspace](frontend/src/clinical) · [Patient portal](frontend/src/portal) · [Shared components](frontend/src/shared) |
| Backend | [FastAPI routes](backend/api) · [Authentication](backend/auth) · [Storage](backend/infrastructure/storage.py) · [Report requests](backend/documents) · [Reminders](backend/notifications) |
| Deployment | [Cloud Run](DEPLOYMENT.md) · [Phone access](PHONE-ACCESS.md) · [Recovery](OPERATIONS.md) · [Release scripts](deploy) |

Rebuild with `npm.cmd --prefix frontend run build` after changing React, CSS or PWA assets. The generated `frontend/dist` directory stays out of version control.

### Clinical and privacy boundaries

This repository documents a pilot. Review the [release checklist](DEPLOYMENT.md#before-real-patient-use) before handling real patient data. Keep credentials, patient records and production screenshots out of Git and issue reports.

Groq processing requires an authorised clinician session and recorded patient permission for the selected scope. The server attempts to mask identifiers in text, but recordings and free text can still identify a person. Chart review excludes billing data, private portal notes, images and PDF contents. If the history exceeds 60 clinical documents or the review payload exceeds 40,000 bytes, the app asks for manual review.

Production keeps the API key in Google Secret Manager. See [deployment and key rotation](VOICE.md#live-setup) and [usage limits](VOICE.md#usage-and-limits). The [medicine reference set](catalogue/README.md) requires local review before activation.
