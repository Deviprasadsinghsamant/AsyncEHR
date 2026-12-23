# AsyncEHR

**A mobile-first dental clinic platform built with React, FastAPI and Cloud Firestore.** AsyncEHR connects the clinic’s electronic health record (EHR) with a patient-controlled personal health record (PHR). Reception, dentists and patients see different parts of the same course of treatment.

[Try the local demo](#run-the-demo) · [Explore the architecture](#architecture) · [Inspect the tests](#verification) · [Read the design notes](system%20design/README.md)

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

The pilot supports **one dentist and one chair per clinic**. Scheduling uses India Standard Time, contact numbers use Indian mobile formats, and the ledger stores money in integer paise. Subscription controls manage access. Payment collection for software subscriptions is outside the pilot.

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
    API -.->|Optional dictation| AI["Groq"]
    S["Private reminder service"] --> DB
    S --> F["Firebase Cloud Messaging"]
```

### Engineering decisions

| Problem | Implementation | Evidence |
| --- | --- | --- |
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
| [Clinic desk](http://127.0.0.1:8766/) and [dentist workspace](http://127.0.0.1:8766/care) | `9000000000` | `demo-visit-only` |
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
| Web application | [React entry](frontend/src/main.jsx) · [Desk](frontend/src/desk) · [Clinical workspace](frontend/src/clinical) · [Patient portal](frontend/src/portal) · [Shared components](frontend/src/shared) |
| Backend | [FastAPI routes](backend/api) · [Authentication](backend/auth) · [Storage](backend/infrastructure/storage.py) · [Report requests](backend/documents) · [Reminders](backend/notifications) |
| Deployment | [Cloud Run](DEPLOYMENT.md) · [Phone access](PHONE-ACCESS.md) · [Recovery](OPERATIONS.md) · [Release scripts](deploy) |

Rebuild with `npm.cmd --prefix frontend run build` after changing React, CSS or PWA assets. The generated `frontend/dist` directory stays out of version control.

### Clinical and privacy boundaries

This repository documents a pilot. Review the [release checklist](DEPLOYMENT.md#before-real-patient-use) before handling real patient data. Keep credentials, patient records and production screenshots out of Git and issue reports.

[Voice assistance](VOICE.md) is optional. When configured and authorised, it can fill blank draft fields for review. The dentist decides which suggestions to add and signs the final record. The [medicine reference set](catalogue/README.md) requires local review before activation.
