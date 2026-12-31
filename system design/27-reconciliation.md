# Phase 12 · Service reconciliation and onboarding

## Finance workflow

In **Billing & accounts → Reconciliation**, select the facility and an IST date. Choose **Check charges** to inspect one page of up to 12 services. The top amounts cover all tracked sources on that date. The filter applies only to the displayed page. Each source links to the facility account. Cashiers and finance supervisors can read the report for their assigned facilities.

| Source | Date and outcome |
| --- | --- |
| Laboratory and imaging | Order date. In-house work stays pending until performed, declined or cancelled. Outside orders show External. Performed services retain their original slot even when invoiced later. |
| Outpatient visit | Completion date for encounters with operations billing enabled. |
| Bed occupancy and dispensed medicines | Physical departure date. The existing ward workflow captures chargeable movements and net issues after returns. |
| Manual charges | The original ledger covers standalone documents. The source report covers event-linked services. |

**Unbilled** means a priced line awaits invoicing. **Needs pricing** requires finance action. **Billed** refers to gross invoicing and does not indicate payment. Use the account and cash ledger for outstanding balances, allocation, credits and refunds. Zero-value waivers, inclusions and external pricing decisions require supervisor authorisation and a reason. An outside order that was never performed in-house is a separate case.

A supervisor can record a page review. For exceptions and unbilled work enter the owner and next action. The server verifies the page again, rejects stale submissions and records a review receipt. A subsequent change invalidates only that page's review. Recording an exception leaves the original charge, invoice and clinical record unchanged. Resolve ordinary pending work in the account. Escalate missing, duplicate, mismatched or unauthorised records to the finance lead before posting corrections.

**Last 14 days** shows page coverage and flags recorded at review. An unreviewed day with zero flags is not evidence of reconciliation. **Check for untracked orders** starts with the newest 32 entries in the facility diagnostic register. Check older pages too, especially during adoption. The report flags untracked historical orders for verification against the original account. It never creates retroactive bills or assumes legacy waivers were approved. Historical consultations and ward services are not bulk backfilled.

Cash close includes tenant-wide counts across facilities. If pages are still open, record who will follow up. Stale totals require a refresh. Later order updates leave the original close and cash totals intact. The dashboard highlights a change since close. Before expanding the pilot, verify two consecutive weeks across all sites with no unexplained missing or duplicate charges. Revisit outstanding reviews after late tests or invoices.

## Clinic launch

1. Open **Registration → Clinic setup** with a clinic-wide manager login. Review team access, services, registration fields, migration, rehearsal, downtime and recovery. Elapsed time runs from the first saved review through completion of all six steps, including pauses.
2. In **Migration**, download the CSV template and preview up to 20 rows at a time. Resolve identity matches explicitly. Stage the reviewed choices. The staging copy contains personal information and is separate from patient charts.
3. Choose **Rehearse import**. This runs the commit logic against isolated copies and validates document sizes. Only rehearsal counts and audit metadata persist. Verify the counts and exercise **Discard** on a rehearsal batch. Check that no chart was created. **Load receipts** shows committed and discarded batches on demand.
4. Preview the intended import again, stage it and choose **Confirm & import**. Recheck matches if the setup or directory changed. A committed chart requires the normal audited correction workflow. Discard applies only to staging.
5. Verify paper intake and duplicate handling. Complete the restore exercise below. Record the successful comparison, record count and recovery time in **Restore rehearsal**. This is a manager attestation. The web app never receives an archive or passphrase.

## Restore exercise

Use a trusted operator workstation and a new file outside the repository, in a protected folder. For the local demo database in the project use the following commands with the exact seeded clinic code. Replace the example path as appropriate.

```powershell
python -m operations.recovery snapshot C:\Recovery\demo-check.acbak --clinic org-000000000002
python -m operations.recovery drill C:\Recovery\demo-check.acbak --clinic org-000000000002
```

The snapshot command also runs an initial drill. For an authorised production exercise use the exact tenant identifier and the matching `--live` flag for both commands. A live snapshot reads tenant documents and incurs project usage. The drill uses the encrypted file locally and writes to an isolated in-memory database. Keep the passphrase outside the application. The temporary UI preview uses its own disposable database.

The pilot utility is bounded to 10,000 documents and 128 MiB of serialized input. It excludes push tokens from the drill and disables restored access. It validates chart, document, ledger, admission and account links. New archives include control totals for orders, source markers, charges, invoices, deposits, payments, credits, refunds, remaining balances, reviews, staged batches and imported identities. Monetary totals use integer paise.

Require a successful exit and `compared=true`. Check `controls.legacy_sources` and `controls.unindexed_orders` independently. Enter `records` and `recoveryMs` from the JSON output. The timer measures decrypt, local restore and verification. Production database provisioning and cutover are separate. An old archive without controls cannot evidence a successful comparison. Investigate failures even if the encrypted file was created. Never overwrite the source database as part of a rehearsal.

## Cost and critical verification

Daily counters and small source pages change within existing service transactions. No new listeners, scheduled jobs or collection-wide queries run on opening the report. History reads up to 14 day documents. Detailed checks read the selected page and linked records. Reads are batched and deduplicated within the request. Reviews revalidate server-side and return counts so the client can update without fetching all linked records again. The independent register check loads one register page, orders and related index pages. Authentication, authorisation, audit and retries add usage. Monitor actual usage and contention on the daily ledger during the pilot.

- `python -m unittest tests.test_reconciliation`
- `python -m tests.emulator_tests --reconciliation`
- `npm --prefix frontend run build` then `node frontend/tests/workflow-layout.mjs --reconciliation`
