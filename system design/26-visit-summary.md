# Phase 11 · Visit summaries and follow-up

## Patient experience

Open **My records** in the existing patient portal. The overview has an English and हिन्दी switch. A clinician can supply next steps and care goals in both languages. If only one is supplied, it appears in either view. Other clinical text stays in the original language. The app does not send records to a translation provider. The language choice stays in the current session.

The next step highlights an outstanding report request first, followed by the clinician’s released instructions and the suggested review date. A suggested review does not reserve a time. The appointment card uses the earliest remaining scheduled slot in India time. The queue card shows the token and position at the displayed refresh time. Open **My queue** for the current queue view.

Reports and prescriptions open through the existing authorised document endpoint. Shared treatment progress excludes unshared courses. Invoice balance sums outstanding amounts on shared invoices only. It is not a settlement quote, insurance determination or estimate of unbilled care.

A patient can see their own queue, upload requests and progress. A family delegate sees released, family-visible documents and appointments. Scheduling and billing grants are restricted to their respective areas. A registration family relationship alone grants no record access. The browser rechecks access before revealing My records after backgrounding. Revoke an account through the existing grant controls. Revocation cannot recall copies already downloaded or printed.

## Clinical experience

1. Start an assigned general medicine consultation. Choose **Follow-up visit** to record interval changes, medication tolerance, monitoring and barriers. Switching templates preserves intentional entries. Authorised medical publishers can set the default for new visits through the service's consultation form settings. Existing pinned visits keep their revision. To adopt the new fields on an older published service, publish a fresh general medicine revision.
2. In **Assessment & advice**, open **Ongoing care plan**. The latest signed version for that patient and service is shown. Assigned clinicians can update the problem, goal, progress, agreed actions and status. The existing care plans entitlement controls new plans and restarting completed ones. A generic outpatient form can also use the plan editor.
3. Enter an optional date and team task together to route a recall to Pending actions during signing. An unresolved task carries forward. Resolve it there before replacing it. The plan update, visit, task and retry receipt commit together. The previous signed visit keeps its plan snapshot. A stale revision requires review.
4. Open **Patient instructions** for the shareable English and Hindi fields. The clinical goal is copied only if explicitly selected. Inspect the patient copy before signing. Release the **Summary** separately from the prescription. Internal monitoring, team tasks and working notes stay in the clinical record. Withdraw the summary to remove it from future portal reads. An amended latest summary prompts the patient to check the correction.

## Read and write costs

The overview uses the existing chart response, with one document read for the latest eligible issued summary when present. Queue visibility uses the existing patient index and active lane heads. The language switch, calculations and appointment sorting run locally. There is no additional polling, external translation, collection scan or scheduled job. Each plan's current state lives on the chart and each signed revision in the existing visit document. Linked reminder status takes a direct lookup. Existing audit, access and reminder writes still apply. Monitor real tenant traffic against the shared project budget.

## Critical checks and pilot

- Run `python -m unittest tests.test_visit_summary tests.test_clinical_phase.ClinicalPhase.test_general` for signing, release, withdrawal, scope restrictions, revocation, repeat visits and idempotent reminders.
- Run `python -m tests.emulator_tests --summary` for the focused Firestore emulator suite.
- Build with `npm --prefix frontend run build`, then run `node frontend/tests/workflow-layout.mjs --summary` for responsive and bilingual checks at 320, 390, 768 and 1280 pixels.

Before rollout, have a Hindi-speaking clinician review the wording. Observe ten participants finding their next step without help. The proposed pilot target is at least eight successes. Compare documentation time and corrections against baseline before claiming the proposed 20% improvement.
