# Organisation console

Open [live administration](https://asyncclinic-phones-136071908493.asia-south1.run.app/admin). The phone service mounts the console only when `ADMIN_LOGIN=1`. Keep the scheduler service private. The console uses a separate owner account and a 30-minute session. Clinical and patient sessions do not grant administrator access.

## First sign-in

1. On the Windows computer where the invitation was created, run `.\Get-AdminSetup.ps1` from the project folder in a private PowerShell window. The code is protected by Windows DPAPI and expires after 24 hours. Do not share screenshots or send it in chat.
2. Select **Set up administrator**. Enter the invited Indian mobile number and setup code. Store the displayed time-based key in an authenticator app. Confirm its six-digit code and set a unique 15–128 character password.
3. Wait for a new authenticator code and sign in with the mobile number or linked email, password and new code. Email serves as an app username. The app does not change Gmail credentials or Google Cloud roles.
4. **Change password** requires the current password and ends every administrator session. Keep the authenticator accessible. After five failed sign-ins wait 15 minutes. If an owner loses their phone or password, follow [account recovery](system%20design/32-security.md#account-recovery).

## Operations

An authorised project operator creates a new owner invitation with `.\deploy\New-AdminInvite.ps1 -Phone $mobile -Email $email`. Each new invitation replaces the local setup file, so finish one enrollment before issuing another. Active accounts cannot be overwritten by this command. Repeat for the same email and number only if the unused invitation expires. Protect access to this Windows profile and its Google Cloud credentials.

For the existing live phone service, deploy the private build with `.\deploy\private.ps1` and then use `.\.venv\Scripts\python.exe -m deploy.phones update-public`. This updates the live image and enables the admin sign-in without changing service IAM. To remove external admin routes, set `ADMIN_LOGIN=0` on the phone service. Keep `PHONE_ACCESS=1`.

The [local demo](http://127.0.0.1:8766/admin) uses mobile `9000000099` and passphrase `demo-owner-only`, with an empty authenticator field. Use only fictional data there.

## Onboard a clinic

1. **New clinic** needs a display name. The default is a 30-day trial. Choose a different subscription state or end date as needed. When restricted or closed, intake stops and existing records remain available. Subscription changes do not collect payments. The dentist and anyone who manages all facilities see a notice 14 days before a trial ends, 7 days before an active plan ends, and after intake pauses. **Continue after trial** opens a support request to you.
2. Select a clinic and choose **Invite staff**. Enter a name, Indian mobile and role. Share the activation link and the 24-hour single-use code privately. Confirm the clinic and recipient. Share the code separately from the link.
3. The recipient sets a personal password, enters the setup key into a time-based authenticator and confirms the current six-digit code. Wait for a fresh code to sign in.
4. Verify credentials before assigning the Dentist role. Dentists can save their dental council registration number when signing their first prescription. **Registration** lets the administrator correct the number. Disable the account to end access.
5. **Disable** revokes staff sessions and pending invitations. **Reinvite** provisions a new code for a disabled account. Existing staff accounts created before the roster feature may need administrative migration. Keep old operator tools for those accounts.
6. Share the clinic's patient portal link with patients alongside their individual chart invitations. Patients need their own access grant.

### Show the product on a live clinic

Fill one empty clinic with invented people, so that you can show every role on the live site. Never use a clinic that treats real patients. The sample dentist manages the whole clinic, and the sample doctors can open every chart in it.

1. Extend the clinic's subscription in the owner console, and finish or close any visit still open in its queue.
2. Run `.\.venv\Scripts\python.exe -B -m operations.showcase --project PROJECT --clinic CLINIC` in your own terminal. Type a new private password and add the setup key it shows to your authenticator app. The published demo passwords are refused.
3. All 12 sample staff use that password and the same authenticator entry. One account accepts each six-digit code once, so wait for the next code before signing in to the same account again. The patient portal needs the password only.
4. On each later day, run the same command with `--today` to put the sample patients back in the queue.

The clinic changes to parallel care, which cannot be undone. The command stops before any change if the clinic already has departments, an open visit or one of the sample mobile numbers. Existing staff and charts are left as they are. Ward care stays closed. To end access, use **Disable** on each sample account in the owner console, and revoke the patient's access from the chart. The sample mobile numbers may belong to real people, so never call or message them.

## Phase 1 · Team and services

The directory is a planning workspace. Opening it does not migrate existing appointments. The legacy dental calendar remains unchanged until parallel outpatient care is enabled. In parallel mode, duty assignments and intake settings control routing. Clinicians can add the service fee to an estimate.

1. In **Organisation → Clinic team**, invite a **Facility admin** with all-facility scope, or use **Manager access** to delegate to a named existing account. A grant covers the selected clinic only. Owner login and clinic login remain separate. A manager also covers the front desk, billing and reports, and never opens clinical notes. In a small clinic, give this access to the doctor who runs it: see [One person, several jobs](system%20design/38-one-person-several-jobs.md).
2. Sign in as that staff member using **Team & services** at `/desk/settings` or the clinic’s `/c/{code}/desk/settings` link. Choose **Custom setup** for a new facility or **Solo dental practice** to preview Chair 1 and a sample Monday–Saturday shift. The latter proposes a duty only when there is exactly one active dentist. Confirm once with **Create directory**.
3. Add a facility if needed, select it and set up **Departments** and **Rooms**. Choose an existing specialty or add one. Under **Services** assign the department, specialty, duration, optional fee and optional nursing intake. A service without current coverage is flagged.
4. Under **Doctors** invite a doctor or use an existing named clinician. Deliver the activation link and one-time code privately. Use the organisation console for replacement invitations. A new **Doctor** account can view its own duties. It cannot use the dental workspace. Editing directory credentials records metadata only. Check the authorised prescriber workflow separately.
5. Under **Assignments** choose a doctor, service, room, duty days, IST shift and effective dates. A leave range pauses the duty while keeping the shift reserved. Split overnight work into daytime shifts. Overlaps for the same practitioner or room are rejected across this clinic's sites. Use **Include inactive** to find and reactivate a retired assignment. Deactivating a directory profile leaves login intact. Use **Disable** in the owner console to revoke login.
6. For site-specific managers select a single facility in **Manager access**. They can schedule eligible clinicians from the clinic roster and manage that site's rooms, departments and services. Only all-site managers can create sites, manage global specialties and credential metadata, or invite doctors from the directory. Reception without a grant sees operational information for the primary facility. Remove a grant to stop editing on the next request.

**Rollback.** The owner can pause and resume an initialised directory for the selected clinic without losing configuration. Pause before reverting a release. Do not deploy a legacy build that lacks role checks while new directory-only accounts remain enabled. Disable those accounts and invalidate their sessions first. Keep the directory and command receipts intact for recovery.

**Cost and scope.** Settings load on demand. The common initialised page uses three keyed reads for session, configuration and roster, excluding retries. The first preview also reads clinic settings. The default API page is 150 rows. The client loads additional pages if needed, then searches and filters locally. No polling, new database, storage bucket or background worker is required. Each edit uses a version check and an audit receipt. Directory settings are bounded at 600 stored entries or 500,000 serialised bytes per clinic. Reassess sizing and split by site before a larger rollout. Access grants and invitations are audited separately.

**Local preview.** Run `npm.cmd --prefix frontend run build` and `.\Start-Demo.ps1`. Use [Team & services](http://127.0.0.1:8766/desk/settings) as `9000000000` with password `demo-visit-only`. The second fictional doctor uses `9000000088` with the same demo password. Both start without an authenticator. Only the demo seeds a setup grant for the first dentist.

**Migration rehearsal.** Run `.\.venv\Scripts\python.exe -m backend.facilities.bootstrap tests/fixtures/directory.json` on fictional or sanitised input. It reports deterministic IDs and unresolved label indexes without opening a database. Resolve ambiguous matches with the operator before any later booking migration. No chart, draft, signed prescription or historical slot is rewritten.

## Phase 2 · Parallel outpatient care

### Try the fictional clinic

Run `npm.cmd --prefix frontend run build` and `.\Start-Demo.ps1`. The demo adds a separate local clinic. Use separate browser profiles for staff sessions.

1. Open the [desk](http://127.0.0.1:8766/c/org-000000000002/desk) as reception `9000000001`. All four fictional accounts in this exercise use `demo-visit-only`. Register one walk-in per queue.
2. Open the same desk as dentist `9000000000` and as general doctor `9000000088` in separate profiles. Start both visits. Each clinician sees their assigned queue. Return a visit to the queue with a reason, then resume it. Finish a visit with a saved draft to find it under **Overview → Unfinished documentation**. General medicine and dental signing are covered in Phase 4.
3. As reception open **Availability**, choose a future day and publish a block for each room. The first time is the patient start and the last is the final patient end. Include setup and cleanup in gaps between visits. A doctor can have multiple assignments. Their times and any shared equipment must be free.
4. Open [patient booking](http://127.0.0.1:8766/c/org-000000000002/portal) as `demo-patient`. Select **Appointments**, then choose a date and filter by facility, specialty, doctor and service. After booking, an overlapping time disappears even in a different room. Another non-overlapping visit is allowed.

### Enable a clinic

- Keep the default workflow until staff review the directory, current prescriber privileges and future appointments. Reception operates across the clinic's sites. Setup grants restrict directory management only. Use separate tenants for isolated institutions.
- Define equipment as a room resource of type **Equipment**. Select shared devices under **Services → Room preparation & equipment**. Use up to four devices per service and 15-minute increments. Assign a room or chair separately. Use leave or close the affected duties for planned downtime. Review pending visits, finish open tickets and resolve unfinished legacy drafts with the originating dentist.
- An all-site manager opens **Team & services → Enable parallel care**. This is an audited, one-way cutover. No automatic migration by doctor label. Legacy appointments appear at reception. Use **Reschedule** to assign a named duty. Unassigned appointments conservatively block overlapping times. Republish online availability. Check tomorrow's schedule and all push registrations before admitting new patients.
- Reallocate or cancel outstanding bookings and drain active tickets before changing a duty. A different doctor, service or room requires a fresh assignment. Finish outstanding drafts before retiring a duty. For handoff within a facility use **Manage → Transfer** before clinical work starts. Direct urgent cases to the clinician in person. Notifications are supplementary.
- **Pause changes** stops outpatient queue, booking, publication and encounter mutations. Read access remains available. Pause before pausing directory administration. Resume only with a compatible build after reconciling outstanding work. Never run a single-chair writer on a converted clinic.

### Cost and verification

The visible desk refreshes one selected lane every minute and on reconnect. The optional **Lower reads** setting changes this to two minutes and makes patient queue refresh manual after the initial status check. It pauses during modal entry and on hidden tabs. A normal refresh reads the staff session, live configuration, directory, roster, selected lane and daily calendar, plus unfinished work for clinicians and the dentist inbox where applicable. The client filters published slots locally. There is no new scheduler or continuous collection listener. Transactions add per-resource locks, ticket receipts and encounter writes. The shared daily calendar and existing document size limits suit a small pilot. A lane stops at 120 active tickets. Monitor actual usage, retries, document sizes and notification delivery before rollout. Free allowances are not enforced spending limits.

Run `.\.venv\Scripts\python.exe -m unittest -q tests.test_outpatient` with fictional SQLite data. Firestore contention, production push delivery and load still need separate validation. See Phase 3 for TV pairing and patient queue positions. See Phase 4 for general medicine signing and nursing intake.

## Phase 3 · Waiting room and patient queue

### Pair a TV

1. The local [two-room demo](http://127.0.0.1:8766/c/org-000000000002/desk) has queue status enabled. For other clinics, enable parallel care first. An all-site manager opens **Team & services → Waiting-room screens → Manage screens → Enable clinic queue status**. First activation indexes current tickets in one transaction. This pilot limits first activation to 100 active duties and 300 open tickets.
2. On the TV, open [the demo display](http://127.0.0.1:8766/c/org-000000000002/display) or the clinic's own `/c/{clinic}/display`. The default clinic uses `/display`. Use a dedicated browser profile with no staff or patient sessions. Do not sign into the desk on a TV.
3. On a separate device open [Team & services](http://127.0.0.1:8766/c/org-000000000002/desk/settings) as the facility manager. The demo login is `9000000000` with password `demo-visit-only`. Select the facility, open **Manage screens** and enter the eight-digit code within five minutes. Confirm the display location in person. Give it a staff-only name, choose up to four queues and assign different neutral room aliases matching physical signs, such as 01 and 02. Omit sensitive services. By default the screen shows the next five tokens. Enable rotation only where showing the full queue is appropriate.
4. Approve and check the screen before leaving. It uses the duty's IST hours and displays no tokens outside those hours. Choose English or Hindi, fullscreen and optional sound locally. Starts and explicit recalls highlight the current token. The chime defaults to off.
5. To remove access, select the site under **Manage screens → Revoke**. The next request fails and clears the TV. A manager with all-site access can disable queue status and revoke all screens at once. Disable it before reverting to a build without queue indexing. Reconcile the active index before restoring a partially rolled-back deployment.

### Try a token

- At [reception](http://127.0.0.1:8766/c/org-000000000002/desk) use `9000000001` and `demo-visit-only`. Register **Mira Example** with `9000000119` in General consultation. Select **Print token** after check-in or from the waiting patient's actions. A slip shows the token, room and arrival time. Use a local printer and disable browser page headers if needed.
- In the [patient portal](http://127.0.0.1:8766/c/org-000000000002/portal) use `demo-patient` and `demo-visit-only`. Open **My queue**. Only the patient account can view its own active tickets. Position counts eligible waiting patients. People ahead excludes the person in consultation. A deferred ticket has no position. Completing or leaving removes access to that queue on refresh.
- Use a separate staff browser profile for the general doctor `9000000088`. Start the visit and use **Recall token** in the active queue card. Confirm the room, person and handoff with staff. The TV cannot establish identity or guarantee waiting times.

### Behaviour, limits and recovery

- Pairing requires a short-lived browser challenge, scoped administrative approval and a single-use exchange. The display credential expires after 30 days. The clinic registry holds digests and approved room mappings. The pilot allows 12 approved devices per clinic. Revoke an old device before replacing it.
- Visible active screens refresh roughly every 15 seconds with jitter. Closed screens wait up to five minutes or until the next opening. The patient view refreshes about every 25 seconds only while open with active tickets. Hidden tabs stop refreshing. A delayed update is marked after 30 seconds. Tokens clear at 60 seconds, on access failure, or sooner at a confirmed session cutoff. If the hardware freezes, switch it off and use verbal calls and slips.
- An active board request reads the device registry, directory, staff roster and one queue document per open lane. Two rooms for ten hours imply roughly 12,000 Firestore reads per TV before retries. A patient refresh reads the grant, directory, membership index and each relevant lane. Polling writes nothing. Arrival, transfer and closure maintain the patient's index. Track actual costs and traffic before expanding. The app does not enforce a spending cap.
- Critical checks use `.\.venv\Scripts\python.exe -m unittest -q tests.test_display` and `node --test frontend/tests/display.test.js`. Validate physical signage, accessibility, actual printer output, TV browser power settings and connectivity at the clinic before rollout.

## Phase 4 · Specialty encounters and nursing intake

### Try it locally

Use the two-room clinic from Phase 2. All the accounts below are fictional and use `demo-visit-only`. Use separate browser profiles. Leave the authenticator field empty in this demo.

1. Open [Team & services](http://127.0.0.1:8766/c/org-000000000002/desk/settings) as `9000000000`. Edit the general consultation service and enable **Include nursing intake** to add a required intake stage for new arrivals. Leave it off for direct starts. The demo nurse already covers both queues.
2. Open the [desk](http://127.0.0.1:8766/c/org-000000000002/desk) as reception `9000000001`. Add a fictional walk-in for the physician. The ticket shows **Intake** until ready. An intake ticket has no waiting position on the patient screen.
3. Sign in to [Nursing intake](http://127.0.0.1:8766/c/org-000000000002/nursing) as `9000000077`. Choose the general queue and open **Vitals**. Verify identity with two independent identifiers. Enter values with the displayed units, repeat or correct a reading, then choose **Save & ready for doctor**. If intake is optional, use **Save observations** on a waiting ticket. Skip only with a reason. No conversion or inferred normal value is applied.
4. **Flag** a measurement or use **Escalate now** for immediate attention. Contact the clinician in person. The assigned clinician opens **Nursing intake** to review the readings and acknowledge the escalation before starting, or refreshes the active chart and acknowledges it there. Follow the facility’s urgent care protocol immediately. The app does not perform automated triage.
5. Sign in to the desk as physician `9000000088` and choose **Start visit**. For a direct assessment before routine intake, use the ticket menu and give the bypass reason. Review the patient banner and measurements, then type the chief complaint. Use **Sections** or **Scroll**. Choose the narrative for the patient copy. Review medicines, tests, estimate and any referral before signing. Signing creates an internal visit, printable summary and a prescription when medicines are present. Print or release each patient document separately. Use an amendment for a correction.
6. Sign in as dentist `9000000000` for a separate dental visit. For a same-site referral, the named recipient opens **Referrals & return reports**, accepts to create a linked ticket, signs the linked visit, then sends the report. The referring clinician reviews and closes it. Finish the first visit before starting a second face-to-face visit for the same patient.

### Clinic configuration and recovery

- Enable parallel outpatient care first. In the organisation console invite a **Nurse**, then use an all-site directory manager’s **Team & services → Clinical forms & intake → Configure** to select duties and an inclusive coverage end date in IST. Clear every duty to revoke access. A nurse cannot prescribe, release records or open the full chart. Review the complete duty list when changing coverage.
- Record the physician’s verified medical registration under **Registration** before real signing. Grant a clinical publisher setup access for the relevant facility. A Dentist manages dental forms and a Doctor manages medical forms. General medicine and dentistry are built in. Services with other specialties stay on private notes until a physician explicitly enables the common outpatient form. It has no specialty-specific fields or voice. Review each service and its local policies before enabling it.
- Preview the selected form, set test ordering and voice availability, then publish. A new encounter pins that revision and any service fee. Use **Restore a previous version** to publish an earlier configuration for future visits. Turn off general or common signing for future visits by clearing its enable option. Existing forms and signed records retain their snapshots. Disabling voice also blocks new processing requests from open charts. The server additionally checks assignment and patient permission.
- **Refresh clinical data** after an intake or profile change. Compare shared history, allergies and current medicines before confirming reconciliation. A newer draft from another tab cannot be overwritten. Copy unsaved edits before reopening a conflicting draft. Offline edits live only in the open page. Use paper downtime procedures if needed.
- Nursing, referral and configuration lists load on demand. Medicine and test search runs in memory. The doctor desk checks the catalogue version between visits and reuses unchanged data. Dirty drafts save on idle or section changes with a minimum interval between automatic saves. Keep monitoring actual usage. There is no hard billing cap.
- Test requests and estimates are recorded with the visit. Phase 5 adds diagnostic fulfilment and charge posting at enabled facilities. For emergency rollback pause outpatient changes, preserve outstanding notes and referrals, and use the compatible application version to reconcile them. Do not delete the new records or downgrade a clinic with outstanding visits.

## Phase 5 · Diagnostics and billing

### Local walkthrough

Start the demo as above. The separate fictional two-room clinic has Phase 5 enabled. All its accounts use `demo-visit-only` with no authenticator code. Use separate browser profiles for different roles. These are local credentials only.

| Workspace | Sign-in | Task |
|---|---|---|
| [Desk](http://127.0.0.1:8766/c/org-000000000002/desk) | `9000000001` | Add a walk-in for General consultation |
| [Physician desk](http://127.0.0.1:8766/c/org-000000000002/desk) | `9000000088` | Start a new visit, open Tests, select Complete blood count and Chest X-ray under Facility services, review and sign. Then finish the visit |
| [Diagnostics](http://127.0.0.1:8766/c/org-000000000002/diagnostics) | `9000000061` | Accept the lab order. Match the chart and accession at collection, receipt and performance. Reject and recollect if necessary. Submit a report |
| [Imaging](http://127.0.0.1:8766/c/org-000000000002/diagnostics) | `9000000062` | Accept the scan, book the scanner, record performance with a unique study identifier and submit a report |
| [Verification](http://127.0.0.1:8766/c/org-000000000002/diagnostics) | `9000000063` | Check the preliminary report. Return it for changes or verify it. Assign a named, time-limited cover if the requester is unavailable |
| [Results](http://127.0.0.1:8766/c/org-000000000002/diagnostics) | `9000000088` | Review, acknowledge, document an action and release. A correction must be verified and reviewed again. A superseded version retains its history |
| [Cashier](http://127.0.0.1:8766/c/org-000000000002/billing) | `9000000064` | Open a till under Shifts. Find a registered patient by phone, collect advances, select pending lines for an invoice, allocate payments, print and share documents |
| [Finance supervisor](http://127.0.0.1:8766/c/org-000000000002/billing) | `9000000065` | Publish tariffs, resolve pricing, manage credits, reverse allocations, refund unused credit and approve a different user's variance |

For the [acceptance ledger](system%20design/17-hospital-workflows.md#acceptance-ledger-in-rupees), open a till with zero float, record a ₹1,000 cash advance, invoice the three sample services at ₹600, ₹500 and ₹900, apply the advance and collect ₹700 against the invoice. Use supervisor access to credit ₹500. The excess ₹200 returns to unapplied funds. Refund ₹200 in cash. The invoice due and deposit both reach zero. Net receipts equal ₹1,500. Use **Issue statement** to freeze a patient copy. **Share with patient** is separate from printing.

### Enable a facility

1. Enable parallel outpatient care. Invite the five operational roles in the organisation console. Staff activate their own credentials. Under **Team & services → Diagnostics & billing access**, select the facility, assign each staff member an end date in IST, and save. Clear the date to revoke. Provide a second finance supervisor for discrepancies on a supervisor-operated till.
2. Sign in as the assigned finance supervisor. Open **Billing → Tariffs**, define facility codes and fees and approve activation. Consultations pin the current tariff or the directory fee on start. In-house tests pin their service on acceptance. Missing prices and unmatched custom requests go to **Needs pricing** after performance. Review the price or record a reason for a waiver, external service or package inclusion. Estimates, recommendations, order signatures, reprints and report amendments produce no service charge. Existing dental quotes retain their separate acceptance and performance workflow. Avoid entering the same service manually in that workflow.
3. Agree local scanner identifiers, coverage shifts and direct escalation procedures. Bookings reserve a named resource within one facility and local day. The pilot stores study references only. Urgent findings stay on the worklist until follow-up. Contact the responsible team directly, log the contact and assign an available covering clinician when needed. Check older pages and refresh at handover. Push delivery is supplementary.
4. For external tests select **External** before signing. The doctor can request a patient upload from the order, review the submitted document and link it as patient-supplied evidence. An upload by itself is never a verified facility result. Cancel unperformed work with a reason. For performed work use a report correction and a separate financial adjustment when appropriate.
5. Open a named till for each shift. Use integer paise and self-pay INR with no added tax in this pilot. Cash movements require confirmation. Enter a unique reference for electronic tenders. No payment gateway moves funds. Count cash including the float. A different supervisor must approve variances. Close all shifts before closing the business day. Late adjustments go through a current open shift.

### Rollback and operating limits

Use **Billing → Tariffs → Active for new visits → Pause for new visits** to stop onboarding new encounters. Started visits keep their original workflow. Continue monitoring unverified results, urgent cases, pending charges and open shifts. Resume using the same control. Keep the compatible server available for existing obligations. Never delete or reimport financial postings to roll back.

The list views fetch on demand and page direct-key summaries in groups of 32. Phone lookup is explicit. There are no new background listeners. Orders, issued reports and posting records are separate from queue summaries. The pilot retains one patient timeline, one facility account per patient and a compact urgent list per site. Monitor document size, contention, retry rate and billing before scaling. Rehearse handoff, printing, reconciliation and downtime in the target environment. Local tests do not establish live Firestore performance or a guarantee of zero cost.

## Phase 6 · Inpatient foundation

**Local simulation only.** Run `.\Start-Demo.ps1` and open the [ward census](http://127.0.0.1:8766/c/org-000000000002/wards). Use fictional data. The primary facility of the two-room demo has two wards with two Standard beds each. Open separate browser profiles for different accounts. All use `demo-visit-only`.

| Role | Phone | What to try |
|---|---|---|
| Reception | `9000000001` | Search by phone, choose the correct chart or register a fictional patient. Reception sees operational status without handover notes, orders or occupancy estimates. |
| Doctor | `9000000088` | Accept requests assigned to this clinician, admit, transfer or end the simulation. |
| Dentist and directory manager | `9000000000` | Receive a transfer or use Settings for ward creation, beds, date-limited coverage, hourly rates and intake pause. |
| Nurses | `9000000077` and `9000000078` | Hold and allocate a bed as the assigned nurse, hand over duty, accept a shift or confirm cleaning. |

### Rehearsal

1. In **East ward**, choose **Request admission**. Use a direct admission, emergency reference or external referral. For a signed outpatient encounter, start from **Desk → History → Request admission**. Select the receiving ward, clinician, nurse and bed type. Enter a reason and any pending work. The patient appears on the ward list without a bed or rent.
2. Sign in as the receiving clinician. **Refresh**, open the request and accept or decline. The requester or assigned clinician can withdraw before admission. A full ward leaves accepted patients waiting. Choose **Hold a bed** for 1–120 minutes. Cancel the hold with a reason or let it expire. Verify the chart, document suitability and record a handover to admit.
3. Filter by **My patients**, **Transfers** or **Handovers**. The clinical record shows linked visit observations and order status when available. Offer a shift to the other nurse. The original nurse remains accountable until the recipient accepts. Escalation records a named recipient and reason. Reassign active duties before removing coverage.
4. Request transfer to **West ward**. Switch to that ward as the receiving clinician, accept, hold a matching bed and complete the transfer. The stay and account continue. The old bed needs cleaning. Select it and confirm cleaning before reuse. Use **Block bed** for an available bed out of service.
5. Check **Occupancy estimate** for each movement and its rate breakdown. Use the Phase 7 discharge workflow below to complete the stay. Open **Archive** for closed requests and stays. Use event history to propose an addendum. Another clinician can approve or reject it. Changes to physical occupancy still require the normal bed controls.

### Operating limits and recovery

- **Settings → Pause admission requests** stops new requests. Keep the compatible demo available to finish existing stays, reconcile missing movements, review changes and return cleaned beds to service. Resume from the same setting. Preserve the original history.
- The local walkthrough requires the designated fictional tenant. The [controlled cloud rollout](system%20design/20-production-review.md) requires an explicitly selected tenant, active primary facility and separate service access. Refresh on demand after another team member acts. There are no polling loops, new cloud listeners or scheduled cleanup jobs. Hold expiry uses server time. The device reminder only warns of stale data.
- The pilot supports up to 20 wards, 60 beds and 160 open request or stay summaries per ward. Event and archive pages contain at most 32 entries. Activity uses direct keys and bounded summaries. Evaluate contention, document size, cost and Firestore concurrency before any live pilot.
- Occupancy measures occupied time since setup divided by staffed capacity time, excluding blocked intervals. All unblocked demo beds count as staffed. Hourly previews split at midnight IST, rate changes and transfers. The running amount rounds to integer paise per movement. Phase 7 sends these amounts to the facility account at actual departure.

## Phase 7 · Inpatient continuity

**Fictional data only.** Use the [ward census](http://127.0.0.1:8766/c/org-000000000002/wards) and accounts from Phase 6. Use separate browser profiles. The local [pharmacy](http://127.0.0.1:8766/c/org-000000000002/pharmacy) account is `9000000066` with password `demo-visit-only`. The [diagnostics](http://127.0.0.1:8766/c/org-000000000002/diagnostics) and [billing](http://127.0.0.1:8766/c/org-000000000002/billing) teams use the Phase 5 accounts. Use **Refresh** after another user acts. Times are IST.

### At the bedside

1. Open an admitted patient. **Chart** records observations, intake and output in mL, assessments, progress, rounds and consultant reviews. Open history to amend an entry. The previous record stays visible. **Tasks** assigns work to the doctor or nurse currently on duty. Escalation moves responsibility to the doctor. After an accepted shift change the new duty holder sees unfinished work.
2. Use **Tests** to order an investigation. The request enters Diagnostics. Performed services post charges through the existing ledger. Use Diagnostics for verification, review, release and correction.
3. In Pharmacy, use **Receive** to record a fictional medicine, lot, expiry, pack count, units per pack and price per base unit. In the ward, the attending clinician opens **Medicines** and enters the matching medicine and base unit with the dose, route, interval, directions and first dose time. Use a fictional product for the rehearsal.
4. The pharmacist selects a matching batch, verifies the order, reserves stock and confirms dispensing separately. The assigned nurse verifies the chart and records the next due dose as given, held, refused or omitted. Only a given dose consumes units. A stopped or replaced order cancels remaining scheduled doses. Earlier outcomes stay intact. Refresh after a handover. Document medication reconciliation before a ward transfer.
5. Return unused units to the original batch or record wastage once the order stops or finishes. **History** shows batch movements. Returned units reduce the amount sent to Billing. The rehearsal counts ward wastage in the dispensed cost. Validate that convention and all unit, tariff, return and expiry rules with pharmacy and finance before any live pilot.

### Discharge and follow-up

1. The attending clinician uses **Discharge** to draft a plan, assign a reviewer and backup, set a review time and optionally link an existing scheduled appointment. Book the appointment separately through the desk. Review time alone reserves no slot. The signed summary includes the clinician-entered take-home prescription, instructions and pending investigations. Open the printable version from the signed record.
2. Finish care tasks, handovers, medication and stock reconciliation before signing. Recheck the plan after clinical changes. Clinical discharge keeps the bed occupied. The attending clinician records release separately, with recipient information. The released document appears in the patient’s PHR timeline. Family, scheduling and billing grants cannot open this summary. The death disposition blocks portal release. To amend before departure, withdraw access, start a new version, review and sign again.
3. The clinician or nurse records actual departure after verifying the chart. Occupancy ends and the bed moves to cleaning. Bed intervals and net dispensed quantities become pending charges exactly once. Open **Billing → Accounts** to review all pending charges, issue an invoice, apply deposits and record payment. A finance supervisor can close the inpatient account with an open till once in-house services are resolved and the facility account has no outstanding charges, debt or deposit. Invoice and receipt sharing is controlled in Billing.
4. Open **Follow-ups** on the ward to find outstanding stays. Review pending results through Diagnostics, record action and release authorised results. Use **Tests** to record patient communication. Corrections reopen result review. Use **Discharge** to record the separate follow-up outcome. Closed stays remain in **Archive**. Reassign the owner and backup before removing coverage.

### Limits and rollback

This rehearsal uses local SQLite and the designated demo tenant. See [release requirements](system%20design/20-production-review.md) for the separate Firestore pilot. The pharmacy role is specific to the single simulated facility. The PHR summary is a versioned snapshot. This release provides timed, whole-unit schedules against one batch per order. Split batches, automatic drug checking, prescribing decisions and live dispensing are outside this simulation. Limits include 60 medication orders and 600 scheduled doses per stay, 80 open tasks, 20 new investigations, 300 batches and 300 active pharmacy orders per site. Review queue capacity before expanding. Histories use 32-entry pages. Censuses, stock and worklists use bounded direct-key reads on demand.

Pause new requests in ward settings if needed. Keep the compatible build available for existing orders, stock, care and follow-up. Reconcile open stays, paper records, balances and results before disabling the pilot. Preserve signed versions and postings. No Firestore migration, live rollout, delivery guarantees or production clinical validation are implied. Follow the [release checks](system%20design/18-implementation-plan.md) before any live ward.

## Phase 8 · Partner modules

Run `.\Start-Demo.ps1`, open [Hospital services](http://127.0.0.1:8766/c/org-000000000002/hospital) and use fictional patients only. All accounts below use `demo-visit-only`. Use separate browser profiles for handovers. The workspace runs in the same local clinic as Phases 6 and 7.

1. Start as reception (`9000000001`). Choose **Emergency → Rapid intake** and record a fictional arrival. The temporary case stays off the waiting-room TV. Link a verified chart or register the patient once identified.
2. As the nurse (`9000000077`) record triage and a future review time in IST. As the doctor (`9000000088`) offer a handover, then accept as the named nurse. Refresh to see the change. Reconcile an admission request after allocation in **Wards**.
3. As the doctor try **Specialty consults** with an existing chart. Save private findings and a separate summary, sign and review release to the patient. For referrals, the dentist (`9000000000`) can act as the receiving liaison.
4. Use a current ward admission with its assigned doctor and nurse for intensive care, maternity, blood and device rehearsals. The laboratory operator (`9000000061`) and verifier (`9000000063`) handle separate blood bank steps. For theatre, choose a 15-minute boundary and allow cleanup time.
5. As finance supervisor (`9000000065`), open a till in **Billing**, issue an invoice and use **Insurance** to reserve and reconcile the payer share. Confirm the remaining patient balance in Billing.
6. As manager (`9000000000`) select the service settings, record training and recovery evidence and pause new cases. Verify active work remains accessible, reconcile the log and resume the service.

See [individual exercises and limitations](system%20design/19-partner-modules.md). Device messages, partner responses and insurance decisions are simulated. Use **Refresh** to update review deadlines. No external requests are sent by the adapters.

## Phase 9 · Requests and shift handover

Use **Pending actions → Shift summary** for overdue work, requests without an individual owner, handovers and escalations. Choose a count to filter. Refresh before handover, check the timestamp and load earlier pages while the summary is marked partial. A summary is specific to the signed-in staff member's permissions. It never signs off a shift or closes an order.

1. In parallel outpatient mode, send a fictional request from **Patient portal → Requests**. Scheduling goes to reception, billing corrections to the facility finance team and clinical questions to eligible clinicians in the chosen service. When only one eligible responder is available, work goes directly to that person. Otherwise a colleague must take the request to read and answer it. An acknowledgement remains open. Perform the actual reschedule or other authorised action in the relevant workspace before resolving the request.
2. Under **Pending actions**, open the request and choose **Offer handover**. The sender retains responsibility until acceptance. A colleague can decline with a reason. Set request availability under **Shift summary → My request coverage**. An unavailable owner returns work to active colleagues. Reception and facility managers see a limited staffing exception if nobody is available. Restore coverage through the roster or dated grants. Request availability does not change shift assignments, appointments, ward or diagnostic cover.
3. A doctor can add an optional team reminder when signing a consultation. It creates an internal recall. For orders, use **Orders and results** to offer time-limited cover, acknowledge the report, record an outcome and complete further action. Record direct contact independently for urgent findings. An amendment requires fresh review. Signing, releasing a report and delivering a notification do not resolve an outstanding follow-up.
4. Under **Shift summary → Result review deadlines**, a staff member with facility management rights can enter the clinical lead's agreed deadlines in minutes. Defaults are immediate for urgent and 1,440 minutes for routine review. Changes apply to new reviews. These are configurable workflow defaults. Agree appropriate local response procedures before use.
5. Opt in to device reminders in the profile menu. Verify the private reminder job separately. Use the staffed worklist even when notifications are unavailable. Reception can open failed deliveries, independently verify the recipient and log the alternative contact method and outcome. A failed delivery and a clinical task have separate completion records.

The existing single-chair clinic inbox remains available for legacy clinics. See the [technical rollout and rehearsal](system%20design/24-workflow.md).

## Clinic isolation

Each new clinic receives its own Firestore records collection and login namespace. The original clinic retains its current URLs and records. Clinic selection uses the URL prefix, never a patient-provided database name. The mobile app starts in single-chair mode until a clinic opts in. Staff sessions, charts, appointment books and catalogues remain clinic-specific. The private scheduler dispatches for enrolled clinics. Check the scheduler deadline, notification delivery and Firestore usage as clinic count grows.

## Feature access

1. Sign in as an organisation owner at `/admin`. Choose a clinic and click **Features** beside Subscription. Check the clinic code. New customers start on Clinic. Existing customers retain their access until you choose a package.
2. Pick a package and compare inherited access with **Allow** or **Deny**. An optional expiry uses India time and reverts to the package default. Select a facility to exclude specific tools at that location. Facility managers can inspect their access in **Team & services**. The role selector previews potential access without granting permissions.
3. In **Limits**, a blank field means no commercial cap. Zero blocks new usage. Active staff and facilities stay available after a reduction. Choose named cover before removing a doctor while above the cap. Perform the actual clinical handover separately. AI allowances count submitted dictation and chart review attempts separately each IST calendar month. Infrastructure and provider quotas remain independent.
4. Choose **Preview impact**. Counts use bounded reads of current queue entries, ward cases, reviews and accounts. Unknown values need reconciliation with the facility. Confirm outstanding work before a downgrade. Switching off multiple consulting rooms blocks new intake on parallel desks and does not convert them to the single-chair workflow.
5. Verify the owner account if prompted. Supply a reference and a reason without patient details. Type the exact clinic code and apply. A different owner must review any pause on new intake within 24 hours. No payment is collected. Existing clinical sign-off, result review, discharge, billing and authorised access to signed records remain available.
6. **History** shows previous settings, timestamps, change references and reviewer identifiers. Restore prior settings for a new preview. Expired exceptions are discarded. To cancel a scheduled change, preview and reapply the current settings with the start time blank. Only one future revision is kept per clinic.

The editor fetches settings on demand and history in groups of five. It never loads clinical notes. A preview is read-only. Concurrent edits and changed open-work counts require another preview. Feature settings are enforced by the server, including requests from tabs opened before the change. Refresh open workspaces after preserving unsaved drafts.
