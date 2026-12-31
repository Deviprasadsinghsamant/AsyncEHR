# Private Cloud Run handover

For the current paired release, follow [15.5 operations and recovery](system%20design/31-stabilisation.md). The public [custom domain](https://healthcare.asyncbros.in) forwards to the separate phone service. Preserve both services and verify their revisions together.

See [phone launch](PHONE-ACCESS.md) for the separate externally accessible login option and rollback procedure. The instructions here apply to the original IAM-private service. [Voice processing](VOICE.md) is independently disabled until configured.

## What is deployed

| Setting | Value |
|---|---|
| Project and Firebase web app | `asyncclinicehr` · `AsyncClinic` |
| Service | [asyncclinic in Mumbai](https://console.cloud.google.com/run/detail/asia-south1/asyncclinic/metrics?project=asyncclinicehr) |
| Database | [Firestore (default)](https://console.firebase.google.com/project/asyncclinicehr/firestore), native mode, `asia-south1` |
| Clinic | AsyncBros Sol. · `asyncclinic_v1/asyncbros/records` |
| Runtime | Python 3.13, FastAPI, built React assets, 1 CPU, 512 MiB, concurrency 8 with two assistant requests at a time, request-based CPU, 0–1 instances per revision |
| Reminders | [Cloud Scheduler](https://console.cloud.google.com/cloudscheduler?project=asyncclinicehr) · `asyncclinic-reminders` · every 5 minutes · Asia/Kolkata |
| Access | Cloud Run IAM first, then a separate clinic or patient login |

The [service address](https://asyncclinic-136071908493.asia-south1.run.app) returns HTTP 403 in an ordinary unauthenticated browser. That is expected. No public access was granted. A phone number and password alone cannot open an IAM-private Cloud Run origin. Keep this deployment for controlled validation. Do not distribute the Google account, ADC file, Firebase administrator keys or a local proxy to staff or patients.

## 1. Open the private deployment

Use PowerShell in the project root on the authorised computer.

```powershell
.\deploy\proxy.ps1
```

Leave that terminal running. Open [the clinic](http://localhost:8080/desk), [records](http://localhost:8080/care) or [the portal](http://localhost:8080/portal) using localhost. Stop the proxy with Ctrl+C after use. Never forward this port to another device. The [Cloud Run developer access guide](https://cloud.google.com/run/docs/authenticating/developers) covers Google identity and the local proxy. If the CLI is absent on another operator computer, install the Google Cloud CLI and its `cloud-run-proxy` component. Use `gcloud auth login` and `gcloud auth application-default login` with the authorised project account. Do not check credentials into source control.

## 2. Create the first staff login when ready

Staff provisioning was intentionally deferred. There are no seeded demo accounts on Cloud Run. Sign in to Google locally with permission to administer the clinic data and run the following in a second PowerShell window.

```powershell
.\.venv\Scripts\python.exe -m backend.admin.staff_setup
```

Enter the staff member's name and Indian number, choose Dentist or Reception and set a unique passphrase of 15–128 characters. The form saves to **the live database**. Create a separate named account per person. For password reset or disable, use the following operator commands with the target database set explicitly.

```powershell
$env:FIRESTORE_PROJECT = 'asyncclinicehr'
$env:CLINIC_ID = 'asyncbros'
.\.venv\Scripts\python.exe -m backend.auth.staff reset
# Or, for a departing staff member
.\.venv\Scripts\python.exe -m backend.auth.staff disable
```

Check the [walkthrough](WORKFLOWS.md) for patient invitations, report review and circulation of released records. The operator subscription tool is `python -m backend.admin.subscription --help`. An unconfigured clinic is in pilot mode. This tool manages subscription lifecycle and intake restrictions. It does not collect recurring fees.

## 3. Verify reminders

The Firebase web app and public Web Push certificate have been configured. The separate scheduler identity has Run Invoker on this service. The private worker also checks a random job header. Restrict access to Scheduler configuration and Cloud Run environment values. Do not paste headers, tokens or credentials into logs or support requests.

1. Use a trusted browser supporting [Firebase Web Messaging](https://firebase.google.com/docs/cloud-messaging/js/client) under HTTPS or localhost. Sign in as dentist or patient, choose **Enable reminders** and allow notifications. Use one account per browser profile.
2. For a consented pilot, book from the linked chart. A scheduled visit enters the patient's reminder window within 24 hours and the dentist's window within 15 minutes. Cancelled or rescheduled slots are recomputed. Recalls are checked from 08:00 IST on their due date. Refresh the inbox and check appointments independently of push.
3. Doctor requests, report submissions, decisions, released documents and portal requests produce generic notifications for eligible devices. No report, patient name, medicine or appointment time belongs in the push payload. Delivery is best effort. There is no guarantee a device will show a notification. Do not use this channel for emergencies.
4. Check Scheduler history, Cloud Run status and the device together. A successful job with no registered devices tests reachability only. Sign out or disable reminders to disconnect a device. Dentist notifications require an active staff session. Patient notifications are bound to the most recent portal login and active grant, up to 30 days after registration. Browser token renewal is checked on reopening the app.
5. To reconfigure after an authorised key rotation, retrieve the **public** key from [Firebase Cloud Messaging settings](https://console.firebase.google.com/project/asyncclinicehr/settings/cloudmessaging). Run `.\.venv\Scripts\python.exe deploy\reminders.py`. Keep the private key in Firebase. The script uses the local ignored `.env.firebase.json` with only `apiKey`, `appId`, `projectId` and `messagingSenderId` from Firebase web app settings. It updates the service and creates or updates the same OIDC scheduler job. Review existing custom configuration before use.

## 4. Deploy a new release

The initial project APIs and identities are already configured. The service uses `clinic-runtime` for Firestore data and FCM delivery. `clinic-build` has Cloud Run Builder. `clinic-scheduler` can invoke this service. Do not grant browser clients direct Firestore access. Retain production rules denying direct reads and writes and review IAM separately. Server access uses IAM.

1. Check billing, free allowances, current revision and recent deployment activity. Create a [project-scoped budget](https://console.cloud.google.com/billing?project=asyncclinicehr) and low actual and forecast thresholds. Avoid concurrent releases.
2. Install the tools in [developer setup](README.md#clean-development-setup) and sign in as a deployment operator. Run all checks, including the local Firestore emulator.
3. Run `.\deploy\private.ps1` from PowerShell. It checks linked billing, compiles React, validates the upload allowlist and runs a private source deployment. The Dockerfile installs backend packages and serves the frontend from the same container. No local credentials, demo database or node_modules should appear in the upload.
4. In Cloud Run confirm Ready, 100% traffic to the chosen revision, minimum zero and unauthenticated access disabled. A direct anonymous request should return 403. Through the proxy the three screens should load and `/api/board` should return 401 until staff sign-in. Check that Scheduler executions return 200. Do not print the complete service or scheduler definition because it contains configuration secrets.
5. If a regression occurs, use **Cloud Run → Revisions → Manage traffic** to route to the last compatible revision. Confirm reminder settings on that revision. Reverting a container does not undo Firestore writes. Preserve compatible images until rollback validation is complete.

## 5. Control cost

Blaze charges for usage beyond shared allowances. Budget alerts do not impose a spending cap. See [Firebase billing guidance](https://firebase.google.com/docs/projects/billing/avoid-surprise-bills). No budget or hard cap was configured by these scripts.

| Resource | Pilot planning |
|---|---|
| [Cloud Run](https://cloud.google.com/run/pricing) | Request-based free allowance uses reference-region prices and is shared across the billing account. Check Mumbai rates and other projects. Zero idle instances reduces compute cost. Cold starts and network traffic still count. |
| [Firestore](https://firebase.google.com/docs/firestore/quotas) | One free database per project, 1 GiB stored, 50,000 reads and 20,000 writes per day. One continuously visible desk for 8 hours polls about 960 times, roughly 1,920 reads if unchanged. Chart access audits, retries, documents and writes add usage. |
| [FCM](https://firebase.google.com/pricing) and [Scheduler](https://cloud.google.com/scheduler/pricing) | FCM has no delivery fee. Three jobs per billing account are covered. One five-minute job runs 288 times daily and consumes Cloud Run and Firestore usage even without a notification. Pause it in Scheduler when the pilot is inactive. |
| [Artifact Registry](https://cloud.google.com/artifact-registry/pricing) and [Cloud Build](https://cloud.google.com/build/pricing) | Watch stored images, build minutes, source staging, logs and egress. Review unused images with a dry-run cleanup policy before deleting anything. |
| Reports | Up to 3 MB of compressed JPEG data per submission, up to about 4 MB after base64 encoding, plus metadata and indexes. At worst a few hundred reports can exhaust the free storage allowance. Track growth and review retention before expanding. |

## Before real patient use

Follow the [eight-phase release review](system%20design/20-production-review.md) for tenant selection, rollout controls, stale installed clients, recovery and queue cost checks. Keep `HOSPITAL_TENANTS` unset until an approved partner rollout.

- Review the public phone service with MFA. Keep the reminder service private. Test sign-in, revocation, invite expiry, shared device privacy, authenticator recovery, rate limits and session timeout.
- Verify Firestore rules, IAM, audit access, legal basis, consent, incident response and retention with the responsible clinic team. Database deletion protection was enabled in Phase 15.5. Managed backups and point-in-time recovery remain off. Use the offline recovery procedure and verify an independent copy before handover.
- Review the file renderer and its dependencies, sandbox and scan untrusted documents appropriately, and confirm whether clinic policy requires originals. The stored images are compressed visual copies. Verify legibility. The helper uses a subprocess with resource limits on Linux, which is not a full security sandbox.
- Dentist access includes prescribing. Verify the clinician before granting the role. The dentist can supply a registration number once at first signing. Check the printed content, correction process and manual safety checks with the responsible dentist. There is no automated interaction checking or pharmacy transmission.
- This release targets a single clinic. Resolve per-document growth limits, long-term archiving, independent tenant isolation, central subscription billing, interoperability and broader acceptance testing before wider use. See [delivery gates](system%20design/10-delivery.md).
