# Phase 15 · Clinical quality

[Roadmap](21-product-roadmap.md) · [Specialty encounters](16-specialty-encounters.md)

## First review

1. Open **Team & services → Clinical quality** in a facility with parallel outpatient care. Select the service and choose **Open review**. Opening the directory never loads quality reports.
2. A facility directory manager uses **Lead access** to appoint a clinician for this facility and specialty. Eligibility requires an enabled account with the appropriate role, active practitioner, current duty and valid credential dates. Leave or expiry suspends lead access. The appointment confers no chart access or publishing rights.
3. An evaluation date is optional. Set it only after the facility has approved the de-identified evaluation set. It covers the named lead through that IST day, for at most 90 days including today. Clear the date and save to stop scoring. Choose **Unassigned** and save to revoke lead access. Existing patient permissions for voice assistance are independent.
4. The lead opens the service from their assigned duties. The selector then includes other active services in that specialty at this facility. Review sections, fields, signing requirements, patient summary, print version, visit defaults and voice settings. Approve or request specific changes once per published revision. Managers can see decisions. Only an eligible assigned lead can make one.
5. A clinical publisher uses **Clinical forms & intake** for changes. A new version needs its own decision. Older reviews are read-only. Open visits keep the pinned version. Reviews are advisory and do not gate manual entry, clinical review or signing.

## Evaluate a pair

Use **Compare** on a current voice-enabled version. Use the facility's authorised sample set and assign each pair a unique sequence number from 1 to 99,999 for that service revision. The facility keeps the sequence mapping separately. Never enter a patient or encounter identifier. Enter one fact per line in each column. The clinician correction must describe the same dictated material.

The browser pairs matching lines, preserving duplicate counts. The lead confirms each judgement, links equivalent wording, marks omissions and unsupported additions, and excludes unrelated changes. A substitution can contribute both an omission and an incorrect addition. Do not mark formatting changes as errors. An empty side is allowed. At least one scored fact is required. Limit each review to 200 comparison rows.

For example, a fictional draft with “Alpha” and “Beta” compared to “Alpha” and “Gamma” has one supported fact. If Beta is wrong and Gamma was omitted, each error rate is 1/2. If Beta and Gamma mean the same thing, link them for two supported facts with no errors.

The comparison never calls a speech service. Text clears on discard, submission or leaving the comparison. Only counts, spoken language, sample number and review metadata leave the page. The clinical visit separately shows the latest reviewed voice draft against edits in **Reviewed dictation**. Pre-existing entries are excluded. No clinical drafts automatically enter an evaluation set. The existing AI permission, clinician acceptance and manual path remain in force.

## Reading the results

Choose **Results**, review dates in IST, then **Fetch results**. Results cover one facility, service and template revision for up to 31 inclusive days. English, Hindi, mixed Hindi and English, and other languages are separate. Each row shows sample size and pooled fact counts. No denominator displays as N/A.

| Measure | Numerator | Denominator |
| --- | --- | --- |
| Omission rate | Omitted facts | Supported + omitted facts in the corrected reference |
| Incorrect addition rate | Unsupported additions | Supported + incorrect facts in the draft |

These are clinician-scored observations on selected material. No real-world performance or safety conclusion follows from the fictional checks. To fix an invalid evaluation use **Withdraw a sample** on its version. It is subtracted from the original review day and its number remains reserved. Rescore under a new number.

## Storage and checks

The [API](../backend/api/outpatient.py) uses tenant-scoped transactions, current staff permissions, the parallel care entitlement and request receipts. [Review logic](../backend/clinical/quality.py) rechecks eligibility and rejects unexpected fields. Changes write audit entries without a patient reference. Scores and withdrawals update one numbered record and one monthly aggregate atomically. Reports read at most three month documents plus authorisation and version metadata, without patient scans, subscriptions or scheduled jobs. The open workspace caches up to eight ranges in memory with timestamps and clears them after changes. Actual costs depend on shared usage.

Run highlighted checks from the repository root after installing dependencies.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_clinical_quality tests.test_clinical_phase.ClinicalPhase.test_revision_and_reconciliation tests.test_pilot.PilotTests.test_dictation_does_not_order
.\.venv\Scripts\python.exe -m tests.emulator_tests --quality
npm.cmd --prefix frontend run build
node frontend/tests/workflow-layout.mjs --quality
```

Before live evaluation the facility must select reviewers, approve representative material for each language, agree how to split facts and adjudicate disputed labels. No approval, production sample or pilot result is seeded.
