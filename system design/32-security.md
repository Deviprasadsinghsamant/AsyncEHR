# Security, account recovery and data retention

This covers the internal review of release 15.5, how to recover an account, what to do in an incident, and what happens to stored data. It is not an independent security assessment. Arrange one before real patient care.

## What the tests now enforce

[`tests/test_access.py`](../tests/test_access.py) reads the route list from the running app and sends each API route a well-formed request as a visitor, with a forged session, with a session from another clinic, and with the wrong kind of session. Each must be refused. Routes that answer without a session are listed in the test, so adding one is a deliberate change. The test covers sign-in boundaries. Permissions within a clinic are covered by the feature suites.

Sign-in replies are identical for a wrong password, a locked account and an unknown account. An account locks for 15 minutes after five failures.

Each visitor can make 18 sign-in attempts and 180 other requests a minute on each running copy of the public service. Each copy stops at 60 and 360 in total. A clinic whose devices share one internet connection counts as one visitor. The visitor address is only used for these limits, never to grant access. The service logs each new forwarding path once, without addresses, so a change at the hosting provider can be noticed.

## Account recovery

Confirm the person's identity through a known contact before any reset. Never accept a request made only by message or email. Never ask for their password or authenticator code.

| Who | What to do |
| --- | --- |
| Staff | An owner opens **Administration**, selects the clinic and staff member, and issues a new invitation. The old password, authenticator and sessions stop working at once. |
| Patient | A dentist verifies identity in the chart, then issues or restores portal access. A doctor can do the same under **Patient portal access** in their own visit with that patient today. The invitation lasts 15 minutes. Only a dentist can change the verified mobile number. |
| Owner | An operator runs the command below from a trusted computer. |

**Lost phone or computer.** A staff member who can still sign in elsewhere opens **My account → Sign out on all devices**. Every session for that account ends at once and its reminders stop. If they cannot sign in, an owner disables the account or issues a new invitation.

```powershell
.\deploy\New-AdminInvite.ps1 -Phone <mobile> -Email <email> -Recover
.\Get-AdminSetup.ps1
```

Both the mobile and email must match the existing owner. The account is locked immediately and stays locked until the owner completes **Set up administrator** at `/admin`. Use the same command if an owner's account may be compromised. The setup code expires after 24 hours. Run the first command without `-Recover` to issue another after it expires.

Keep two owners enrolled on separate phones, so losing one phone does not stop administration.

## Incident steps

1. **Contain.** Choose the narrowest action that stops the problem.
   - One staff account: disable it in **Administration**.
   - An owner account: use the recovery command above.
   - A patient login: a dentist revokes it in the chart, or a doctor in their current visit with the patient.
   - The whole public service: run `.\.venv\Scripts\python.exe -m deploy.phones close`. This takes every clinic offline, so move to paper records first.
   - A faulty release: follow the rollback step in the [release runbook](31-stabilisation.md#release-procedure).
2. **Preserve.** Write down times, request IDs, account IDs and who took each action. Do not delete accounts or records. Cloud Run request logs are kept for 30 days, so export the relevant period early to restricted storage.
3. **Assess.** Check the chart's access list, the owner audit entries and sign-in activity. Record which clinics and patients were affected, and what was viewed or changed.
4. **Notify.** The clinic's responsible person decides who must be told, and when, with legal advice. Reporting deadlines can be short. Confirm the current rules and contacts before going live, and keep them with this runbook.
5. **Recover.** Rotate any exposed secret, verify access as each role, reconcile activity recorded on paper, then reopen. `python -m deploy.phones publish` restores public access after its checks.
6. **Learn.** Record the cause, the fix and a test that would have caught it.

## Data retention

The app does not delete records automatically. Signed documents are corrected by addendum and accounts are disabled, which keeps the history intact.

| Data | Current behaviour |
| --- | --- |
| Charts, prescriptions, results and billing | Kept until an operator removes them |
| Audit entries and request receipts | Kept, and grow with use |
| Uploaded reports | Stored as redrawn page images. The original file is discarded. |
| Dictation audio and transcripts | Not stored by the app. Check the AI provider's own terms. |
| Request logs | 30 days |
| Deployed images | Newest five |
| Uploaded build source | 30 days |
| Offline backups | Kept by the operator. Deleting live data does not change them. |

Before real patients are entered, each clinic needs to confirm in writing how long it must keep each type of record, who approves deletion, and how it answers a patient's request for a copy or erasure. Patients can already export their released records from the portal. Build automatic archiving only once those periods are agreed.
