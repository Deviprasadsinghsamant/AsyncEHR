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
- Patients see the date, time, room and preparation in the portal. They do not see their place in the scan queue, and there is no push reminder for scans yet.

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

The specialty headings, scan safety questions, order warnings, the seven-day repeat window and the answer target for feedback are starting values. No clinician has approved them yet.

## Not built yet

Next: diet and kitchen orders, implant register, ICD-10 coding, order sets, notifiable disease alerts, health packages, infection surveillance, push reminders for scans and the patient's place in the scan queue.

Larger, later: outpatient pharmacy with purchasing, housekeeping and linen, equipment maintenance, medical records department, staff rosters and payroll.

Needs a partner or an agreement: scan image viewing through PACS, lab machines, insurers, ABDM and online payments.
