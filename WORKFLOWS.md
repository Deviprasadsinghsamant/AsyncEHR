# Clinic walkthrough

Use the [demo accounts](README.md#run-on-this-computer). Never use real patient information in the demo.

## Front desk

Under **Records → Availability** a dentist or receptionist publishes a dated block with the dentist's display name and visit length. Slots use India time. Publish morning and afternoon sessions separately. Patients open **My care → Appointments**, choose the date and confirm an available time. The server checks the published slot and the shared chair again at booking. The booking links to the signed-in patient's chart. Self-service permits one scheduled or checked-in visit per day. Use a change request for an existing visit. Withdraw a published time to stop offering it. Withdrawing a time preserves confirmed bookings.

1. Add a walk-in or appointment with name and mobile. Age in years is optional. The desk links a unique matching name and mobile or creates a new chart. Use **Choose chart** for a family sharing a number or to distinguish two people with identical names. Resolve ambiguous matches with the patient before proceeding. Mark priority if appropriate. The queue puts priority cases first and shows deferred visits separately by status. Only one patient can be called or in consultation.
2. Use **Book appointment** for the single shared chair. Start times are 15-minute increments in India. Open **Appointments** to move, cancel or check in. Use a chart's Appointments tab when the appointment should already appear in that person's portal.
3. The dentist taps **Start visit** to open the consultation directly. **Return to queue** frees the chair, **Mark left** records a departure, and **Finish visit** records completion. Save any changes first. History shows closed visits with names struck through. The dashboard counts collections less refunds for the day. The visible desk polls every 30 seconds, pauses during form entry and refreshes on visibility changes.

Urgent patients appear first. Alert the dentist directly. The dentist acknowledges the handoff on the queue or starts the visit. The time and clinician are shown on the board. See [shift and outage steps](OPERATIONS.md).

## Dentist

**Timeline** groups clinical and financial records by date. Search record labels, clinicians, dates and saved complaint previews. During a consultation choose **History** to view full prior records without leaving the draft. Access is limited to the linked clinic chart, including submitted reports. Patient-private notes remain private.

The only required consultation narrative is **Chief complaint** at signing. Incomplete drafts may be saved. Prescription safety review and signing confirmation still apply. Adding a medicine to the catalogue requires only a name. Pick a route and form when known. **Catalogue → Review** contains inactive [imported presentations](catalogue/README.md). Review each entry individually. **Catalogue → Rules** controls local suggestions. See [voice and manual suggestion workflows](VOICE.md).

1. Start from the queue or find a chart in **Patients** by mobile. Check the name and available age or birth information, especially for shared numbers.
2. **Consultation** includes history, current medication, allergies, findings, assessment, plan and advice. The draft saves to the server every minute while dirty. Save before navigating away. Review the timestamp. Only one draft per patient is supported.
3. Tap any of the 32 permanent teeth or select by name. Adjust tilt and FDI or Universal numbering. Choose surface, type or select a finding and add a note. The projected crowns are illustrative. Signed findings remain in tooth history.
4. Add a medicine once via **Catalogue** or **New medicine**. Names, ingredients, strengths, forms, aliases and routes are searchable in memory. The catalogue loads when the doctor opens the workspace and refreshes after changes or on demand. Retired products cannot be signed. In **New medicine → Prescription preset**, set default instructions using the route above. Use **Set preset** or **Edit preset** for an existing catalogue medicine. During prescribing, **Save directions as clinic preset** stores the first preset. Edits to an order apply only to that visit. Check the dose, route, timing, duration, quantity and directions for this patient.
   In **Catalogue → Tests & imaging**, add clinic tests, scans and optional search aliases. In **Consultation → Tests**, search locally, enter a one-off order with **Add test**, or save a reusable option with **New catalogue test**.
5. **Review & sign** requires a chief complaint and an active dentist session. The first prescription asks for a dental council registration number if the profile has none. Subsequent prescriptions use the saved number. Review allergies, current medicines and contraindications before prescribing. Signing opens the printable prescription when medicines are present, otherwise a consultation summary. The document captures tests, clinical findings and follow-up details at signing. **Print / Save PDF** uses the browser print dialog. The patient portal receives the document only when the dentist releases it. **Timeline → View** supports printing or saving as PDF. Share individual eligible documents after checking consent. Corrections append an addendum. A cancelled prescription needs a replacement if appropriate.
6. Add a follow-up reminder or clinical image under **Timeline**. **Inbox** holds recalls, submitted reports and requests. Verify the chart, carry out any scheduling change separately and respond. An acknowledgement alone does not change appointments or issue prescriptions.

## Requested health reports

1. In the demo, search `9000000119` and open Mira Example. Under **Reports**, specify the requested document, instructions and a deadline within 90 days.
2. Open [My care](http://127.0.0.1:8766/portal) as `demo-patient`. Refresh and choose **Reports**. Only the patient linked to that request sees a file picker. Family, billing and scheduling delegates cannot submit. With no open request there is no upload control.
3. Choose one JPEG, PNG or unencrypted PDF up to 4 MiB and five PDF pages. Verify the document and consent. The service validates content and produces compressed JPEG page copies. Original files, PDF signatures, forms, text layers and metadata are not preserved. Keep originals and verify legibility before clinical use.
4. **Inbox → Open chart → Reports** lets the dentist inspect the pages, review or reject, and reply. A rejected or expired request requires a new request. Cancel unused requests. The server rechecks scope and request status after rendering, and deduplicates identical retries.

## Fees and receipts

The dentist adds procedure fees in **Catalogue**. Use a chart's **Estimate** tab to choose site, quantity, discount and expiry. Issue the quote and reopen it on **Timeline**. Record acceptance for selected lines. The dentist then records completed work, consent and the invoice. Open an invoice to post confirmed payments, including the reference for noncash methods. Print the receipt. The dentist may issue a credit or record a refund with a reason. These actions record transactions only. Confirm actual funds independently. The dentist closes a day under **Ledger** after reconciling cash and documenting differences.

## Patient and delegate access

The dentist uses **Access** after verifying identity and authority. Set scope and expiry. Give the ID and 15-minute activation code privately. On **My care** enter the ID, choose a passphrase of at least 15 characters, expand **Activate an invitation** and enter the code. Later use the ID and password. Revocation blocks further reads and submissions. Previously viewed or downloaded copies may remain with their recipients.

Patient and family access includes shared records and separate private notes. Use **Shared history** to explicitly send selected information. Scheduling delegates have appointment requests. Billing delegates have released financial documents and correction requests. Notifications are optional on supported trusted devices. Sign out on shared devices. The PWA caches its shell only. New requests and clinical work require connectivity.

## Access and privacy

The dentist records consent decisions in **Timeline**. Use **Access** to update a verified mobile number. This ends all portal sessions for that chart and requires identity verification to reissue access. The patient can use **Privacy** to withdraw delegate access, change password or download released records in volumes of ten. Keep downloaded copies private. Private health notes are excluded unless selected.

Enabling reminders on a patient device selects quiet hours from 9 pm to 8 am IST by default. Time-sensitive reminders can expire while muted. Sign-out, expired authorisation or revocation stops delivery. Check appointments and requests in the app even if no push arrives. Dentists can review invalid device and exhausted retry alerts in **Inbox**. No push guarantees delivery.

## Reusable treatment plans

1. In the dentist workspace, open **Catalogue > Treatment plans > New treatment plan**. Set a name, default notes and sittings. Days later is the gap from the previous sitting. The first sitting uses the patient plan start date. The dates are targets only.
2. Add catalogue procedures or custom cost lines, fees, quantity, tooth, sitting, discount and quotation notes. Untick an item to offer it as an optional addition. Add default lab tests, scans, chairside tests and any reviewed catalogue medicines with directions. Save the template. Editing creates a new version. Archiving removes it from new selection. Existing patient copies keep their original settings.
3. Open a patient and complete the consultation manually or with dictation. Before the tooth chart, choose **Treatment plan > Clinic template**. The local demo has **Demo restoration - 5 sittings**. It includes a fictional medication and two fictional investigations. The initial estimate is INR 5,000. Choose Optional filling to make it INR 5,800.
4. Adjust dates, fees, teeth, line notes, discounts, tests and prescription directions for this patient. Add custom lines for patient-only costs. Manual entries stay separate when switching plans. Use **Edit** in Prescription for changes to patient-specific directions. Never use the shared catalogue editor for a one-off patient fee.
5. Select **Save draft & review estimate**. Check the selected items, terms and totals, then enter the validity date and explicitly issue the quotation. The normal acceptance, procedure, invoicing and receipt workflow applies. Changes to the draft do not rewrite issued quotations. Release only after checking the patient and intended contents.
6. **Appointments > Planned sitting** pre-fills a visit name and target day. Choose the actual time and duration, verify the schedule and book each visit. A past target starts the date picker at today. The schedule continues to enforce one chair.
7. Review the prescription, tests and optional procedures for this patient before signing. Selecting a template never issues a prescription, orders a test, invoices a patient or books a visit.

## Finding your way around

On the clinic desk, choose **Add walk-in** or **Book appointment**. Choose the three dots next to a patient to manage a queue entry or appointment. Use the week strip to view a date. The small queue search filters the displayed list by name, token or phone. The search button in the header or Ctrl K opens the separate patient chart lookup.

On a phone, use the menu at the top left for workspace pages. The profile button at the top right opens reminder settings and sign-out. Inside a chart, use the tabs below the patient's name. In **Consultation**, pick the view that works for this visit.

- **Sections** opens one page at a time. Use the arrows, choose a section by name or use the phone picker. Skip optional sections freely. **Review & sign** returns you to Notes if the chief complaint is missing.
- **Scroll** keeps the whole form on one page. Use the section names or **Jump to section** to move directly to a field group.
- **Set clinic default** appears when the selected view differs from the clinic preference. A dentist can use it to set the starting layout for the whole clinic. Reload other workspaces after saving their drafts to see the change. Until a preference is saved, visits start in Sections.
- Switching layouts keeps partially entered fields in the open visit. Finish any **Add** actions and use **Save draft** before leaving the chart. Use **History** for past records. When available, tap **Voice & AI** to record immediately after permission. **Stop** sends the note and automatically requests suggestions if chart review is enabled. **Cancel** discards the recording. Open the arrow beside the microphone to type instead or manage permission. See [Voice notes](VOICE.md).

### Check the cash drawer

In **Ledger**, choose the business date above the cards. Check net collections and net cash separately. Enter the opening float and the amount counted. The difference is the count minus expected cash (opening float plus net cash). Explain any difference and verify that posting is finished before closing the day. Only the dentist can close it. Transactions for the selected day appear below the summary.

## Treatment progress

- Open a saved plan in **Progress** and choose **Start tracking**. Signing, issuing a plan quotation or booking a planned sitting also starts tracking. The sitting order and target dates then stay fixed. Adjust actual bookings as treatment progresses. Once quoted, changes to procedure prices or selections require a new plan. Each new course has its own totals even if it uses the same clinic template.
- Choose **Share with patient** to publish this plan's sitting names, dates, completion status and aggregate amounts to the patient account. The totals include invoices that have not been separately released. This does not publish consultation text or grant access to delegates. **Stop sharing** removes the view on the next refresh.
- **Schedule** books a visit or links a suitable appointment from this chart. Moving or cancelling a linked appointment updates the tracker. Target dates alone do not reserve chair time. **Mark complete** and **Reopen** are dentist actions. Finishing the queue entry does not certify completion.
- Use **Estimate → Issue plan quotation** for linked charges. Net paid includes refunds. The remaining estimate subtracts net paid and credits. Invoice due includes only invoiced work. Standalone quotations and historical invoices without a course link are excluded.
- In the isolated demo, look up Mira Example at 9000000119. A sample plan starts with two of five sittings complete, INR 1,500 paid, INR 3,500 remaining and INR 500 due on invoices. Open **Progress** as demo-patient to compare. Existing patient plans are preserved.

## Clinic KPIs

Clinic staff can open **KPIs** from the desk or patient directory. Select the report type and dates, then choose **Fetch data**. The overview combines all sections. The four focused reports are Financial activity, Patient flow, Appointments and Clinical activity. Dates use IST and include both endpoints. Last month covers the preceding calendar month. Custom ranges extend up to 92 days.

The dashboard does not fetch KPI data when opened or when editing filters. It recalls up to eight aggregate results in the same signed-in browser tab. The **Last updated** badge shows when the server calculated that report. Select a previous result in **Recent reports** or choose the same filters to view it again. **Fetch data** explicitly refreshes the selection. Signing out clears the report history. No individual patient chart is read for analytics.

The daily summaries use existing visit, appointment and ledger documents. Nonfinancial reports skip ledger reads. The new clinical event counters start with this release. A late appointment without check-in is unconfirmed. Attendance counts checked-in, completed and early-departure bookings among elapsed and attended slots. All visits count separately, including repeat visits by one person.
