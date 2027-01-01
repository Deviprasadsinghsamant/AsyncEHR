# Hospital scenarios

Where each everyday situation is handled, what staff do, and what is still missing. Everything here has been tested with fictional data only. Ward, theatre, ICU and blood bank features stay off for live hospitals until a site has accepted them.

## Scans and tests by appointment

**Tests & scans** lists orders waiting for a time. A manager first adds each room or machine under **Rooms**: opening hours, minutes per test, the daily limit and how many places are kept for urgent tests.

1. Reception opens an order and sees the earliest time.
2. If the day is full, the next free day is offered. Full days say so.
3. Staff read the time to the patient and tick that the patient agreed. Without that, nothing is booked.
4. If the patient declines or wants to think, staff record it and the order stays on the list.
5. On the day, staff mark the patient as arrived. The day list numbers everyone waiting and shows who is next.

- Only urgent orders use the places kept for urgent tests. An operator can go past the limit with a reason. Reception cannot.
- The app matches tests to machines by name, so an X-ray is not offered in the MRI room. A manager can list exceptions.
- Closing a room moves its patients to **Needs a new time**. Nobody is moved without being asked.
- Some rooms ask about pregnancy, implants, kidney disease or contrast reactions. Every question must be answered before the patient can be marked as arrived. "Yes" or "Not sure" holds the scan until a doctor clears it.
- Patients see the date, time, room and preparation in the portal. Once they have arrived, the portal shows how many people are waiting before them, if the clinic shares its queue.
- Patients who allowed notifications get a reminder the day before. A moved or cancelled test drops its reminder.

Code: [slots.py](../backend/operations/slots.py), [bookings.py](../backend/operations/bookings.py).

## Patients moving between places

| Situation | What staff do |
|---|---|
| Another hospital calls about a patient | **Referrals & transfers → Patient coming here**. A doctor accepts or declines and says where the patient should arrive |
| That patient arrives | Reception matches the chart or opens a new one. An outpatient joins a doctor's queue |
| We send a patient elsewhere | The doctor writes the letter from the visit or ward stay. It is signed, printed and kept in the chart |
| A transfer to another hospital | It waits for their answer. Only an emergency may leave earlier, with a written reason |
| The patient leaves | Staff record the transport, escort and condition, and confirm the papers went along |
| The other hospital also uses AsyncEHR | Managers link the two with a one-time code that lasts seven days. The letter, answer, arrival and reply then appear on both sides |
| Another branch of the same clinic | Same steps, no link needed |
| Outpatient to ward, ward to ward, discharge | Already in **Ward census** and the visit screen |

A link passes letters and answers only. It never opens the other hospital's charts, staff list or reports. Either side can end it. Printed letters show allergies as "Not recorded" when nobody filled them in, and carry the police case number.

Code: [cases.py](../backend/transfers/cases.py), [links.py](../backend/transfers/links.py).

## Diagnoses, order sets and packages

| Need | What staff do |
|---|---|
| Diagnosis codes | A doctor adds codes under **Codes & order sets**, one at a time or by pasting two columns from a spreadsheet. During a visit or discharge, doctors search by name or code, mark each diagnosis as confirmed or suspected and choose the main one |
| Common diagnoses | The same page counts signed diagnoses per month and facility, without patient names |
| Order sets | A doctor saves the tests, medicines and advice usually needed for one problem. In a visit the doctor sees the full list first. Tests and advice start ticked, medicines never do. Nothing already written is changed |
| Health packages | The finance supervisor adds a tariff of type **Package** with its tests and one price. The package is charged once, when its first test is done. Its tests show as **Included** |

- **No code list ships with the app.** Each clinic adds codes it is allowed to use. WHO publishes ICD-11 under CC BY-ND 3.0 IGO. It allows commercial use, but codes, names and links must stay unchanged and WHO must be named. No equally clear free licence was found for ICD-10.
- A diagnosis can also be written without a code.
- The package price is fixed on the day it is ordered. Taking one test out of a package does not lower the price.
- Removing a package from a visit asks whether its tests should stay.

Code: [library.py](../backend/clinical/library.py), [packages.py](../backend/billing/packages.py).

## Diseases to report

When a doctor signs a visit or discharge with a listed diagnosis, a report is prepared under **Safety & feedback → Disease reports**. It is due the next day and shows in pending actions until someone records where it was sent.

- One report per patient and disease in 30 days. A suspected case that is later confirmed comes back to be sent again.
- Pneumonia, diarrhoea, flu-like illness and similar are only counted, not reported one by one.
- The weekly count follows the weekly surveillance forms and runs from Monday to Sunday.
- The app does not send anything to the government. Staff send reports through IHIP or the district office, and tuberculosis through Ni-kshay.
- If the notes mention a listed disease that is not among the diagnoses, the visit screen asks the doctor to add it. Free text alone never creates a report.

The disease list comes from the 2009 weekly forms of the national surveillance programme plus tuberculosis. **Each clinic must confirm the current list and deadlines with its district surveillance office.**

Code: [diseases.py](../backend/safety/diseases.py). The screen and server are tested against the same [examples](../tests/disease_rules.json).

## Implants

A doctor or nurse records the product, maker, model, lot, serial number, place, surgeon and MRI safety from the visit or ward stay.

- After a recall, search by maker plus lot, serial number, model or product. The list shows each patient's phone number and who has been told.
- An implant that is not marked MR safe raises the MRI warning until it is removed. MRI safety starts as "Not known".
- Patients can open and print an implant card in the portal. Letters to other hospitals list the implants.
- Corrections keep the earlier wording.

Code: [implants.py](../backend/safety/implants.py).

## On the ward

| Need | Where |
|---|---|
| Lines, catheters, ventilators | **Admission record → Infection control**. The ward board shows which day each device is on |
| Isolation | Same tab. The bed shows the precautions, and cleaning notes say when the last patient was isolated |
| Infection caught in hospital | The doctor records it. The manager gets it as an incident to review |
| Infection rates | **Infection rates** in the ward menu: cases per 1,000 device days, by month |
| Diet | **Admission record → Diet**: type, food preference, needs, allergies, fluid limit and nil by mouth |
| Meals | **Meals** in the ward menu prints a list for the kitchen and records what was served or refused |

- Device days are counted at midnight and follow the patient to another ward. An infection that starts on the day of a move or the day after counts for the ward the patient left.
- A patient without a diet order, or who is fasting, is shown as **Do not serve** and cannot be marked as served.
- The kitchen has no login of its own yet. The ward prints the list.

Code: [infection.py](../backend/wards/infection.py), [kitchen.py](../backend/wards/kitchen.py).

## Housekeeping

Cleaning rounds, requests, linen, laundry and the medical waste register have their own guide: [37 · Housekeeping](37-housekeeping.md). When a patient leaves a ward bed, housekeeping sees the bed, marks it as cleaned, and a nurse then makes it available.

## Safety and feedback

| Need | Where |
|---|---|
| Police case (MLC) | **Safety & feedback → Open a police case**. Works without a chart for an unknown person. The label shows on the chart for every team |
| Incident or near miss | Any staff member can report. Managers review the cause and what will prevent it |
| Feedback and complaints | From the portal or reception. Managers answer, with a three-day target |
| Same test ordered twice | A test ordered in the last seven days needs a reason before it can be ordered again |
| Unsafe test for this patient | Notes that mention pregnancy, a pacemaker or implant, kidney disease or contrast reactions raise a warning. The doctor must say why the test should go ahead |
| Unattended computer | The screen locks after 15 idle minutes. Unsaved work stays, and the server refuses requests until the password is entered |

- Warnings read English words only and can miss things. They support the doctor's own check.
- Police case labels stay on the chart after the case is closed. Entries are never deleted.

Code: [register.py](../backend/safety/register.py), [alerts.py](../backend/operations/alerts.py), [ScreenLock.jsx](../frontend/src/shared/ScreenLock.jsx).

## Private notes

Gynaecology and mental health headings can now be added to the common form. Answers under private headings are stored as a separate record. They are left out of the visit note, patient copy, prescription, voice assistant and exports.

- Only the author can read them. The author can allow a named colleague for up to 90 days.
- Another clinician can open them urgently with a reason. That lasts for the day, is logged and is shown to the author.

Code: [private.py](../backend/clinical/private.py).

## Needs a clinician's approval before real use

The specialty headings, scan safety questions, order warnings, the seven-day repeat window, the answer target for feedback, the reportable disease list, the infection counting rules and the diet choices are starting values. No clinician has approved them yet.

## Not built yet

The outpatient pharmacy has its own guide: [36 · Pharmacy](36-pharmacy.md).

Larger, later: equipment maintenance, medical records department, staff rosters and payroll.

Needs a partner or an agreement: scan image viewing through PACS, lab machines, insurers, ABDM and online payments.
