# Support, invoices and leaving clinics

These tools use the existing database and need no paid service. They have been tested with fictional data only.

## Help requests

Any signed-in staff member opens **My account → Help & support**, chooses a topic and describes the problem. The dentist and people who manage all facilities see every request from their clinic. Others see only their own.

- Answer from **Administration → Operations → Support**. Fetch the clinic's operations first. The clinic list shows who is waiting and marks urgent requests.
- A clinic can have 10 open requests with up to 12 messages each. The 20 most recent solved requests are kept.
- Messages with a phone number or a long ID number are refused. Names and medical details cannot be detected, so the screen asks staff to leave them out.
- Nobody is alerted. Agree a phone contact with each clinic for problems that stop patient care.

## Trials and renewals

The clinic's managers see a notice when a trial has 14 days left, or an active plan has 7. It stays through the seven days of grace and after new intake pauses. To convert a trial, agree the plan with the clinic, record the invoice and payment, then set **Subscription** to active with the new end date. Recording a payment does not change access.

## Invoices

1. Open **Operations → Subscriptions**. Save **Your business details** once. Leave GSTIN empty if you are not registered.
2. Save the clinic's billing details.
3. Record the invoice and choose **View invoice**, then **Print / Save PDF**.

- Without a GSTIN the page is titled Invoice and says no GST is charged. With one it is titled Tax invoice. You must also enter the service code (SAC) and GST rate. The price you type is before tax.
- Tax is split into CGST and SGST/UTGST when both sides are in the same state. Otherwise it is IGST.
- Numbers run in one series for each April to March year, such as `AE/26-27/0001`. A void invoice keeps its number.
- Each invoice keeps a copy of both sides' details. Later edits do not change it.
- Add a UPI ID to print a payment QR code. Money goes straight to that account. The app cannot see the payment, so check your bank or UPI app before you confirm it.
- Ask an accountant to confirm your registration, service code, rate and layout before the first real invoice. Credit notes, SEZ supplies, e-invoicing and tax returns are not covered.

Automatic card or UPI collection still needs a payment provider, its test keys and a separate approval.

## When a clinic leaves

The clinic gets a folder it can open without AsyncEHR. It is made from a backup file on your own computer, so it reads nothing from the live service.

1. Agree the date, who receives the records, how they are handed over and how long you keep a copy. Finish open visits, reports and accounts.
2. Save the clinic's backup to an encrypted drive.

```powershell
.\.venv\Scripts\python.exe -B -m operations.recovery snapshot E:\Recovery\clinic.acbak --live --clinic <org-id>
```

3. Make the readable folder. It must not exist yet.

```powershell
.\.venv\Scripts\python.exe -B -m operations.handover E:\Recovery\clinic.acbak E:\Handover\clinic --live --clinic <org-id>
```

4. Open `index.html`. Compare the patient, document, visit and payment counts in `contents.json` with the clinic. Have the clinic confirm receipt in writing.
5. Set the subscription to closed and record **Offboarding and export handover** in Operations. Closing pauses intake. It does not delete anything.

The folder has a page for each patient with signed documents and report images, a page of police cases, incidents, feedback and transfers, spreadsheets of patients, visits, documents, payments, orders, registers, staff and activity, and `records.jsonl` for another system to import.

- The files are not encrypted. Use an encrypted drive and delete spare copies.
- Passwords, sessions, portal logins and devices are left out. So are the private notes patients keep in their portal. Patients can download those themselves.
- Notes restricted to their author are listed without their content. Private answers in unsigned visits are left out. Add `--include-restricted` only with the clinic's written approval.
- Deleting a clinic's records from the service needs a separate decision, because the clinic may have to keep them by law. There is no delete command.
