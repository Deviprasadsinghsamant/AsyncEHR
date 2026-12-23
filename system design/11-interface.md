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

## Interaction conventions

- Use one primary action per task. Keep the patient's name and token in view when changing queue status. Confirm actions that end a visit or cancel an appointment.
- Use the staff search button or Ctrl K to look up a phone number. Only a submitted search sends a lookup. Queue filtering stays on the device.
- Keep urgent text visible even when other actions are in the patient menu. Reserve red for errors and urgent attention. Pair color with explicit labels.
- Use the avatar menu for sign-out and reminder settings. Keep token refresh mounted across navigation. Never place patient data in the service worker cache.
- Desktop navigation collapses into the menu on narrow screens. Patient chart sections remain reachable in a horizontal tab strip. Consultations support a section at a time or continuous scrolling. Both layouts use the same mounted forms and share one draft. See [clinic usability](12-clinic-usability.md).
- Load DM Sans from the local build. The build copies its license alongside the font. Keep the PWA cache list in sync when introducing static assets.

## Review checklist

Check staff and portal sign-in, compact and full navigation, appointment date selection, queue search and registration, staff search, progress, clinical drafts, the dental chart, report refresh and print layout. Include narrow phones, short laptops, long names, empty schedules, prior-day visits and keyboard focus. Use fictional data in the isolated demo.
