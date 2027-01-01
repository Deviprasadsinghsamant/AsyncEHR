# 38 · One person, several jobs

Small clinics rarely have one person per job. This guide covers who can do what when a doctor also runs the clinic, and how to give someone extra work.

## The manager account

The role is stored as **Facility admin** and shown as **Manager**. With "All facilities" access, a manager can:

| Area | What the manager does |
| --- | --- |
| Front desk | Sees every doctor's queue, adds walk-ins, books, moves and cancels appointments, registers patients |
| Money | Takes payments, opens and closes tills, approves differences, changes prices, closes the day, reads the ledger |
| Services | Books tests, handles transfers, and sets up the pharmacy and housekeeping |
| Running the clinic | Team and services, KPIs, codes and order sets, safety registers, online availability, history |

A manager cannot start a visit, write or open clinical notes, or read results. Opening a patient's record shows the bills and other desk papers only, and is written to that patient's access history.

A manager of one facility sees that facility only. The patient list, ledger, KPIs and availability cover the whole clinic, so they need "All facilities".

## A doctor who runs the clinic

When you invite the doctor in the organisation console, answer **Runs the clinic** with "Yes, every facility". For someone who already has an account, use **Manager access**. They keep their own role for treating patients and can do everything a manager can, with one login.

- Their own queue opens first. **Start visit** appears only on their own queue.
- The menu keeps their clinical work on top, with **Front desk & billing** and **Manage clinic** as closed groups below it.
- When they are the only doctor in the clinic, all notes are theirs to read. Once another doctor joins, each doctor's notes stay with that doctor and the people they share them with.

### A new clinic with one general doctor

**Team & services → Create directory → One-doctor clinic** creates Outpatient care, Room 1, a 15-minute consultation and the doctor's hours, and turns on the queue. A clinic whose only doctor is a dentist gets a chair and a 30-minute consultation instead.

## Giving someone extra work

**Team & services → Who does what**: choose the person, the work and the last day. Clear the date to take the work away. It also stops by itself after that day.

| Extra work | Opens |
| --- | --- |
| Reception | Queue, bookings, patients, registration. Needs a manager of all facilities, because patients belong to the whole clinic |
| Cashier, Finance supervisor | Billing and accounts |
| Lab operator, Imaging operator, Result verifier | That part of Tests |
| Pharmacist | Selling medicines and stock |

Clinical roles cannot be given this way, and housekeeping accounts cannot receive extra work. A manager who is not a doctor cannot give themselves work in Tests, because it shows results. Only a registered pharmacist may sell medicines. A doctor may supply their own patients where the drug rules allow it, so check before giving a doctor pharmacy work.

Someone with several jobs in Tests chooses one under **Working as**.

## Checks by a second person

Some steps need a second person: a till that does not match, a purchase order, and a lab result. The rule stays whenever another active person in the clinic could do the check. If there is nobody else, the same person may approve, and the record shows their name on both steps.

## For developers

- `backend/auth/jobs.py` holds the rules. An account keeps its `role`; extra work is `jobs = {job: {facility: last day}}` on the staff record and in `org-staff`.
- While someone works in another job, `actor["role"]` is that job, `actor["post"]` is their own role and `actor["where"]` lists the facilities. Clinical endpoints always use the person's own role.
- Pages for billing, pharmacy and tests send `X-Clinic-Desk`. It only chooses between jobs the person already has. It never adds access.
- Tests: `tests/test_jobs.py`, `frontend/tests/menu.test.js`.
