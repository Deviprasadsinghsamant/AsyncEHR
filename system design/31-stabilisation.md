# 15.5 · Release and recovery

The public login is [healthcare.asyncbros.in](https://healthcare.asyncbros.in/desk). The [owner console](https://healthcare.asyncbros.in/admin) uses a separate session. Firebase Hosting routes to the existing phone service. The private service runs the reminder worker. Keep their images compatible and keep the hospital allowlist off until site acceptance.

## Owner handover

Choose a clinic in Administration. Open **Operations**, select a month and choose **Fetch operations**. The checks and support tickets are clinic-wide. Invoices are monthly. No chart or payment account details are needed. The register makes no background requests.

- **Onboarding** records an evidence code per item, including training, restore drill and access review. Enter a code only after verifying the underlying evidence. Reopen checks when responsible staff, credentials, policies or systems change. Offboarding is a separate final step.
- **Support** shows requests the clinic sent from **My account → Help & support**, then the internal incident register. Answer a clinic's request here. It appears in the clinic's own panel. The clinic list and **Pending actions** show how many clinics are waiting. No email or phone alert is sent, so check the console daily and agree a phone contact for urgent problems. See [support, invoices and leaving clinics](34-commercial.md).
- The **internal incident register** records priority, category and external case references. Clinics cannot see it. Contact the on-call responsible person by the agreed channel before recording an urgent incident. Another owner can take over with a handover reference. Only the current owner can resolve it. Up to 100 open tickets and the 20 most recent resolutions appear together. Transaction receipts preserve older actions.
- **Subscriptions** records one current invoice per month and the full, separately received INR payment. Add your business details and the clinic's billing details to print an invoice. Reference codes are mandatory. Correct an incorrect payment record before voiding an invoice. Voiding never transfers money. Reversal reserves the original payment reference against reuse. Review actual access separately under clinic settings. Automatic collection needs a payment provider.
- **Pilot review** remains the source for adoption, measured usage and cost allocation. Use project billing and Firestore metrics for the same dates. The manual ledger cannot verify a gateway settlement.

## Offline backup procedure

Use a designated operator workstation, the repository virtual environment with requirements-dev.txt installed, an authorised Google login and a mounted, encrypted removable volume. Keep the passphrase separate from the media and the repository. Never send it in chat. The CLI prompts privately. The following paths illustrate a removable drive.

1. Choose a quiet window. Complete in-flight care and coordinate a write pause across clinics, including owner changes. Each namespace is read as it was at one moment. The set is not a single database-wide snapshot.
2. Run the command from the repository root against an existing empty external folder. A snapshot reads the original clinic, owner records and each registered clinic in **asyncclinicehr**. This uses Firestore reads. The tool counts the records first and prints the number. It stops before reading if the backup needs more than 40,000 reads, because the whole project gets 50,000 free reads a day. In that case save one clinic a day with `operations.recovery`, or accept the cost with `--allow-charges`. The count itself costs one read per 1,000 records. There is no size limit. In a local rehearsal with 342,000 fictional records, about a year of a busy clinic, writing took 54 seconds, checking took 25 seconds, the file was 61 MB and memory peaked at 370 MB. Reading from Firestore adds time and must finish within an hour per namespace.

```powershell
.\.venv\Scripts\python.exe -B -m operations.offline snapshot E:\ClinicBackups
```

3. Confirm a fresh dated subfolder, a successful exit and `verified: true` in the JSON result. Preserve earlier sets. A missing verified manifest means the set is incomplete. The tool uses the existing password-based encryption, seals a checksum manifest and verifies each saved file with an isolated in-memory restore. Treat the archive as sensitive, including identity and session material.
4. Use a separately authorised clean workstation without cloud access to recheck the exact dated folder. No production credentials or network are required for verification.

```powershell
.\.venv\Scripts\python.exe -B -m operations.offline verify E:\ClinicBackups\<dated-folder>
```

5. Record counts, scope, elapsed time, offline verification and exceptions under a non-clinical evidence code. Remove the volume and secure it. Rotate independent media. Perform a supervised export at the agreed close of each operating day and before migrations. Assign a second person to investigate missed runs. No unattended cloud backup or scheduled local task is installed.
6. Keep the hosting configuration, authorised identity recovery procedure, deployment revision IDs and secret **references** in a separate restricted recovery register. The archive excludes external integrations, infrastructure, external assets and secrets managed outside the database.

On recovery, stop new writes, preserve the source and use paper continuity records. Verify the most recent complete set. Reconcile all activity since its timestamp. The drill disables restored login material, skips push registrations and checks links and control totals. It does not repopulate production. A real cutover requires an isolated recovery environment, controlled identity reissue, verified chart, order and ledger samples, clinical and operational sign-off and a separate authorised restoration. Never overwrite the serving database with an unverified export.

## Release procedure

1. Use a clean checkout containing the custom-domain session middleware. Build the frontend and run the [critical workflow](../.github/workflows/critical.yml). Tests use fictional records and disposable browser profiles. Check the Firestore emulator load sample. Verify budgets and the Cloud Run revision IDs serving traffic. Preserve the last compatible images.
2. Stage with `./deploy/private.ps1 -StageOnly`. Check the new revision, then route private traffic explicitly to its verified ID only when authorised to resume. Verify private access and run `python -B -m deploy.phones update-public` once the release gate passes. The source allowlist includes the on-demand registration tools. The existing phone identity, secret bindings and IAM are preserved. Reuse the private service image digest. Do not run initial staging or publication again. Then publish the page files built by the same run with `firebase deploy --only hosting --project asyncclinicehr`. Until that finishes, the domain shows the previous pages with the new app, so keep the gap short.
3. Run `python -B -m operations.health --compare --cloud` immediately after release. From the deployed checkout this compares pages and assets at both addresses, which catches a missed Hosting deployment, verifies staff MFA mode and the signed-out board response, then checks Cloud Run configuration, database deletion protection and the last reminder scheduler attempt. Use `python -B -m operations.health` for a lighter public check. Check Cloud Run request errors, latency, memory, instance limits and Firestore consumption separately. Checks run on demand. They do not deliver incident notifications. See [alerts](#alerts).
4. Record an opted-in device reminder and verify arrival with the receiving person. A successful scheduler attempt cannot prove delivery. Check owner, staff, patient and display sessions through the custom domain, shared-device sign-out and a physical print. Do not use a real patient's chart as a smoke test.
5. If a new release fails checks, freeze new activity, account for completed commands and compare schemas. A compatible previous version can be restored using `gcloud run services update-traffic SERVICE --to-revisions=REVISION=100 --project=asyncclinicehr --region=asia-south1` separately for each affected service. Return the pages to the matching version too, using **Roll back** in the [Hosting release history](https://console.firebase.google.com/project/asyncclinicehr/hosting/sites/asyncclinicehr). The phone updater attempts traffic rollback on smoke failure. Never roll back to a reader that exposes new restricted records or cannot process pending work. Reconcile before resuming. Traffic rollback does not undo records.

## Alerts

`operations.alerts` sets up one uptime check and four email rules: the site is not responding, a server error, a failed reminder job, and a request limit being reached. Preview and status change nothing.

```powershell
.\.venv\Scripts\python.exe -B -m operations.alerts preview
.\.venv\Scripts\python.exe -B -m operations.alerts status
.\.venv\Scripts\python.exe -B -m operations.alerts apply --email <address>
```

Apply needs an operator who can edit Cloud Monitoring. Running it again updates the same rules and leaves any others alone. Use a mailbox someone reads during clinic hours. The address is stored in Google Cloud and must not be committed here.

The check opens the public sign-in information page from three locations every 15 minutes, so an outage can take about 20 minutes to report. Log rules send at most one email an hour each. A paused reminder schedule, slow pages and unusual spending do not trigger them. Set a [billing budget](https://console.cloud.google.com/billing?project=asyncclinicehr) for spending. A budget sends emails and does not stop charges.

As read on 31 December 2026, [Google's pricing](https://cloud.google.com/products/observability/pricing) gives each project one million uptime runs a month without charge, and says alert rules become chargeable no sooner than 1 September 2027. This setup uses about 8,900 runs a month. Review the price before that date.

## Keep the app awake

The public app sleeps after a quiet spell and takes about 6 seconds to wake. `deploy.awake` adds one scheduled visit every five minutes to a page that reads no clinic records. It is off until an operator turns it on. Status changes nothing.

```powershell
.\.venv\Scripts\python.exe -B -m deploy.awake status
.\.venv\Scripts\python.exe -B -m deploy.awake on
.\.venv\Scripts\python.exe -B -m deploy.awake off
```

Google allows three scheduled jobs per billing account without charge. Reminders use one. The tool refuses to add a fourth job to this project but cannot see jobs in other projects on the same billing account. It reduces slow starts and does not guarantee that none happen.

## Escalation and outstanding external acceptance

For an access incident, isolate the affected service or account, revoke sessions and review grants and devices. Preserve timestamps, request identifiers and access evidence in a restricted case file. For clinical or financial discrepancies, contact the clinical lead or finance supervisor immediately, use the downtime register and reconcile source records before resuming. Track the case using only a reference code. An access change or support ticket alone does not close the underlying issue.

Keep hospital and partner services gated pending a staffed ward rehearsal, supported medication review and an agreed partner interface. Obtain independent security and privacy review, physical device and printer evidence, a production recovery exercise, real notification receipts and site sign-off before real care. Managed backups, point-in-time recovery, automated payments and live national or external exchange remain outside this release.
