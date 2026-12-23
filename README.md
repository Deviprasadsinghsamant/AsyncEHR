# AsyncEHR

AsyncClinic · AsyncBros Sol.

See [Organisation administration](ORGANISATION.md) for clinic onboarding, subscriptions and staff invitations.

Read the [pilot operations and recovery guide](OPERATIONS.md). Review the [phone launch and rollback guide](PHONE-ACCESS.md), [voice setup](VOICE.md) and [medicine review set](catalogue/README.md). Public access and external speech processing require separate operator actions.

A React 19 and FastAPI pilot for one dentist, one chair, Indian mobile numbers and Asia/Kolkata visit times. The mobile desk, clinical workspace and personal health record share one API origin. Use the [clinical walkthrough](WORKFLOWS.md), [private deployment guide](DEPLOYMENT.md) and [design and roadmap](system%20design/README.md).

## Run on this computer

From PowerShell in the project root, run `.\Start-Demo.ps1` and open [the demo](http://127.0.0.1:8766). Use only fictional information. The demo stays on loopback in `data/demo.sqlite3`. Sign in as `9000000000` or open [My care](http://127.0.0.1:8766/portal) as `demo-patient`. Both use `demo-visit-only`. Staff can look up Mira Example using `9000000119`.

`.\Start-Clinic.ps1` on port 8767 connects to the real default Firestore database in `asyncclinicehr` using local Application Default Credentials. Treat everything saved there as live. Keep demo and live accounts separate. To open the deployed private service follow [the proxy steps](DEPLOYMENT.md).

## Clean development setup

Use Python 3.13, Node.js 24 and npm. Install the Google Cloud CLI only for live administration. Rebuild after changing React, CSS, worker or manifest files. FastAPI serves the compiled output.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\Start-Demo.ps1
```

## Where to change things

| Area | Source |
|---|---|
| App composition, headers and static files | [backend/main.py](backend/main.py) |
| FastAPI routes for staff, scheduling, charts and integrations | [backend/api](backend/api) |
| Passwords, sessions, invitations, operator tools | [auth](backend/auth), [admin](backend/admin) |
| Chair, queue, appointments and version checks | [scheduling](backend/scheduling) |
| Charts, clinician actions, tasks, medicine catalogue | [clinical](backend/clinical) |
| Estimates and money in integer paise | [billing](backend/billing) |
| Report requests, storage and rendering | [documents](backend/documents) |
| Outbox, appointment reminders and FCM delivery | [notifications](backend/notifications) |
| SQLite and Firestore transactions | [infrastructure](backend/infrastructure) |
| React entry and sign-in | [frontend/src/main.jsx](frontend/src/main.jsx) |
| Workspace features | [desk](frontend/src/desk), [clinical](frontend/src/clinical), [billing](frontend/src/billing), [portal](frontend/src/portal) |
| API client, buttons, dialogs, theme and push controls | [shared](frontend/src/shared) |
| Static assets, safe shell caching and push events | [frontend/public](frontend/public) |
| Build and release | [frontend/build.mjs](frontend/build.mjs), [deploy](deploy) |

`frontend/dist` is generated. Avoid editing it directly. The React code handles screen state. FastAPI checks permissions and invariants on every command. The browser never connects directly to Firestore. Clinical writes include a chart revision and a request UUID. Check the current record before retrying an operation with an unknown outcome. Scrub patient data from examples, screenshots and logs.

## Quality checks

```powershell
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tests.emulator_tests
.\.venv\Scripts\python.exe -m ruff check backend tests deploy --select F
```

The emulator command needs Java and a locally installed Firebase Firestore emulator JAR. It uses a disposable local process and a demo project ID. The API suite tests transactions, scope, replay handling, report submission and notification delivery with mocked FCM. The frontend benchmark fails on network access during search. Format with `npm.cmd --prefix frontend run format` and `.\.venv\Scripts\python.exe -m ruff format backend tests deploy`.

See [release gates](DEPLOYMENT.md#before-real-patient-use) before handling real patient data. The wider system design includes work outside this single-clinic pilot.
