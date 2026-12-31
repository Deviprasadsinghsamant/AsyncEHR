# One-chair pilot operations

These steps cover the asyncbros namespace in the default Firestore database. The demo uses a separate local SQLite file. The command line tools are excluded from the web image.

## Start of shift

- Check the clinic name, date in India, active dentist, last sync time, yesterday's unfinished patients, pending requests and failed notifications. Verify a working phone and paper fallback. Assign a named person to the inbox. Use named logins and enrol staff MFA before phone launch.
- Review appointment blocks and publish availability explicitly. Reconcile outstanding payments before closing a day. Review reminder device consent after device or contact changes.
- Escalate urgent cases directly to the dentist. A generic push and the queue indicator supplement that handoff. The dentist can acknowledge immediately or start the visit to acknowledge. Only a dentist can defer, clear priority or mark an urgent patient left after acknowledgement. Follow clinic emergency procedures regardless of app status.

## Outage and handoff

1. Pause booking changes and online check-in. Inform the shift lead and clinician. Use the clinic's numbered downtime log with the minimum identifiers, date, token, urgency, times, responsible clinician and disposition. Never rely on stale browser data.
2. Keep clinical notes, orders, payment references and receipts in the approved secure downtime record. Mark what was actually administered, issued, collected and shared. Verify patient identity and allergies independently. Avoid recording details in consumer messaging or local browser storage.
3. On recovery, check the live schedule and ledger first. Match each entry using independent identifiers. Reconcile conflicts with the clinician before entering missing information. Preserve original service times and references. Never duplicate payments or prescriptions. Have a second person verify balances, pending reports, recalls and handoff. Record who reconciled and when.
4. If privacy or integrity is in doubt, restrict access, preserve evidence and notify the clinic lead for incident assessment. Use the [phone rollback](PHONE-ACCESS.md) if applicable. Restore only after approvals, reconciliation and validation.

## Encrypted snapshot and rehearsal

Install `requirements-dev.txt` in an isolated operator environment. Use an access-controlled encrypted drive outside the workspace. Keep a unique, randomly generated recovery passphrase in the clinic's approved password manager separately from the archive. It is requested privately. A lost passphrase prevents restoration. Choose a fresh filename each time.

```powershell
.\.venv\Scripts\python.exe -m operations.recovery snapshot E:\Recovery\demo-001.acbak
.\.venv\Scripts\python.exe -m operations.recovery drill E:\Recovery\demo-001.acbak
```

The example uses the local demo only. For an approved real snapshot, authenticate an authorised read-only operator with Application Default Credentials. Use a different filename and append `--live` to both commands. This explicitly targets `asyncclinicehr/asyncbros`. A live snapshot reads the clinic's entire records collection as it was at one moment. Budget for one document read per record, retries and transfer. There is no size limit. Finish within an hour of starting, which is how long Firestore keeps that moment. An incomplete snapshot fails and leaves no file. Check [Firestore pricing](https://cloud.google.com/firestore/pricing) before running. No scheduled export or paid backup was enabled.

The archive contains highly sensitive clinical, financial, audit and account material including authentication data. It uses a random salt, scrypt and authenticated Fernet encryption. Records are saved in numbered parts, so a missing, repeated or reordered part is refused. Files made by earlier releases still open. The tool verifies the written file and reconstructs records in a temporary in-memory SQLite database. It removes delivery data and disables sessions, accounts, grants and sharing in the rehearsal copy. It checks chart contact links, document ownership, report parts, catalogue decoding and daily ledger totals. It outputs counts only. Check counts against the clinic's control totals. A failed check must be investigated before accepting the backup.

The drill never restores over Firestore. Database indexes, IAM, rules, Secret Manager, Cloud Run configuration and external services require separate recovery plans. Before real use, agree backup frequency, storage location, retention, recovery point and recovery time with the clinic. Test a full authorised restore in isolation, rotate secrets, independently check access and sharing, reconcile post-snapshot changes, then obtain sign-off before cutover. See [managed backup options](https://cloud.google.com/firestore/docs/backups). No cloud disaster recovery guarantee is implied by a local drill.

## Verification

Run from the project root. The emulator requires a local Firestore emulator JAR and Java. It uses a synthetic project and separate namespaces.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -m tests.emulator_tests
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

The synthetic recovery case includes a quote, acceptance, invoice, receipt, refund, credit, patient report and unrelated request. It checks wrong-clinic and corrupted-archive rejection. No production chart or credential is used by the suite.

## Release boundary

The current pilot covers one clinic, one dentist, one chair and adult permanent teeth. The signed-in patient can export released records, change a password and revoke delegate access. A verified contact change revokes all portal accounts and reminder devices for the chart. A dentist may reissue the original patient invitation after verifying identity again. Delegates require new grants. Consent entries record a decision independently of access and document-release actions.

Staff onboarding, dentist approval of the catalogue and prescribing setup, real-device push tests, privacy review of external processing, cloud recovery rehearsal, clinical review, independent security review and finance acceptance remain operator or clinic release steps. Use the [deployment checklist](DEPLOYMENT.md) and [phone controls](PHONE-ACCESS.md). Keep internet access closed until the owner approves launch.
