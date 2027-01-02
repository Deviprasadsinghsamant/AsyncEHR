# Clinic interface

## Design priorities

The front desk handles interruptions throughout the day. Keep the person in the chair, the next action and the waiting list visible together. Group daily operations separately from reporting and catalogue administration. A dentist should be able to reach a patient chart from the queue or a phone lookup. A patient should see only their own portal navigation.

## React component map

| Component | Responsibility |
| --- | --- |
| [ClinicShell](../frontend/src/shared/ClinicShell.jsx) | Responsive navigation, global search, account and reminders |
| [navigation](../frontend/src/shared/navigation.js) | Staff destinations and role-specific links. FastAPI enforces permissions independently. |
| [UI](../frontend/src/shared/UI.jsx) | Buttons, forms, fields, modal dialogs, tabs and visit slots |
| [Theme](../frontend/src/shared/theme.css) | Type, spacing, color tokens, fields, focus treatment and breakpoints |
| [DentalArt](../frontend/src/shared/DentalArt.jsx) | Decorative inline SVG for the desk and sign-in. Keep the interactive odontogram in the clinical module. |
| [Queue](../frontend/src/desk/Queue.jsx) | Current chair, next patient, queue search, urgency and patient actions |
| [Schedule](../frontend/src/desk/Schedule.jsx) | Shared week picker and appointment views |
| [Dashboard](../frontend/src/analytics/Dashboard.jsx) | On-demand reports and per-session history |

## Who sees what in the menu

Each role sees its own daily work. Being allowed to open a page is not a reason to list it. The table lives in `staffMenu` in [navigation](../frontend/src/shared/navigation.js), and hiding an entry never changes what the server allows.

| Role | Always shown | Under **More tools** |
| --- | --- | --- |
| Doctor | Overview, queue, appointments, history, results, referrals | Roster and leave, nursing intake, tests, codes, safety, team |
| Dentist | The same with patients and inbox | Roster and leave, history, nursing intake, tests, availability, catalogue, codes, safety, team |
| Reception | Overview, queue, appointments, patients, registration, tests, referrals, ledger | Roster and leave, history, availability |
| Nurse | Nursing intake, roster and leave | |
| Lab and imaging operator | Orders and results, tests, roster and leave | |
| Result verifier | Orders and results, roster and leave | |
| Cashier | Billing, roster and leave | |
| Finance supervisor | Billing, pharmacy, roster and leave | |
| Pharmacist, housekeeping | Their own page, roster and leave | |
| Manager (Facility admin) | Overview, queue, appointments, patients, registration, billing, every service and every setting. No clinical notes | |
| Doctor or dentist who runs the clinic | Their own list above, with **Front desk & billing** and **Manage clinic** as closed groups | |
| Anyone given extra work | Their own list, plus the pages of that work. See [One person, several jobs](38-one-person-several-jobs.md) | |

- **Manage clinic** holds team, rosters, registration, ledger, KPIs, codes, safety, pharmacy and housekeeping. Only managers see it, as one closed line under their own work. A dentist working alone is the manager.
- **Report a problem** is open to all staff where several people work in parallel. It leads to an unsafe event, a cleaning request or app support.
- Ward census and hospital services appear only where wards are on.
- Put a new page in the one or two roles that use it daily. Use **Manage clinic** for its settings and **Pending actions** to bring anyone else to it.

## Interaction conventions

- Use one primary action per task. Keep the patient's name and token in view when changing queue status. Confirm actions that end a visit or cancel an appointment.
- Use the staff search button or Ctrl K to look up a phone number. Only a submitted search sends a lookup. Queue filtering stays on the device.
- Keep urgent text visible even when other actions are in the patient menu. Reserve red for errors and urgent attention. Pair color with explicit labels.
- Use the avatar menu for sign-out and reminder settings. Keep token refresh mounted across navigation. Never place patient data in the service worker cache.
- Desktop navigation collapses into the menu on narrow screens. Patient chart sections remain reachable in a horizontal tab strip. Consultations support a section at a time or continuous scrolling. Both layouts use the same mounted forms and share one draft. See [clinic usability](12-clinic-usability.md).
- Load DM Sans from the local build. The build copies its license alongside the font. Keep the PWA cache list in sync when introducing static assets.

## Review checklist

Check staff and portal sign-in, compact and full navigation, appointment date selection, queue search and registration, staff search, progress, clinical drafts, the dental chart, report refresh and print layout. Include narrow phones, short laptops, long names, empty schedules, prior-day visits and keyboard focus. Use fictional data in the isolated demo.
