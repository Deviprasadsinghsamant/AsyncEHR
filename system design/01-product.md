# Product comparison and scope

Public first-party materials reviewed 22 December 2026. These are documented capabilities, without hands-on testing or a pricing comparison. Product editions and regions vary. Omitting a feature here says nothing about its availability.

| Reference and setting | Documented pattern | Design consequence |
|---|---|---|
| [Oracle Health Patient Administration](https://www.oracle.com/health/revenue-cycle/patient-administration/) and [Revenue Cycle](https://www.oracle.com/health/revenue-cycle/) • hospital | Links registration, scheduling and check-in with EHR and financial workflows, including patient self-service. | Keep booking, arrival, care and billing distinct but linked by IDs. A walk-in can skip booking. Later add pre-registration without rebuilding encounters. |
| [Epic MyChart](https://www.mychart.org/l/en-us/) and [proxy access](https://www.mychart.org/l/en-us/help/proxy/) • patient | Patients can schedule, see medicines, results and bills, share information and manage care for relatives under organization policies. | Separate the signed-in account from the subject of a record. Make family access explicit, scoped and revocable. Show the selected person on every screen. |
| [Practo Ray navigation](https://help.practo.com/practo-ray/navigation/) and [clinic features](https://www.practo.com/providers/clinics/ray) • ambulatory | Queue and calendar sit together. Records, billing, communications and follow-ups are part of the practice workflow. | Default to a single daily worklist. Put reschedule, check-in, next visit and follow-up actions beside the relevant person. |
| [Open Dental chart](https://opendental.com/manual/graphicaltoothchart.html), [procedure entry](https://www.opendental.com/manual/entertreatment.html) and [treatment plans](https://www.opendental.com/manual/treatmentplan.html) • dental | Tooth selection, numbering options, surface-specific procedures, planned and completed work, priorities and saved treatment estimates. | Keep tooth observations separate from treatment, use stable site codes, preserve plan alternatives and price each version independently. |

## What to build

**First releasable workflow** includes every step in the [walk-in story](README.md). In addition, include a medical history and allergy review, procedure consent, signed corrections, attachment controls for dental images, clinician tasks with owners, a cash close report, patient exports, an audit view, backups and a rehearsed downtime procedure. Include an in-app doctor inbox even if paid messaging is disabled. The patient account is optional.

**Next after pilot evidence** • Waitlist offers and cancellations, online booking and deposits, recurring recalls, family delegation self-service, verified structured medicine imports, multilingual instructions, secure messaging with coverage rules, multi-chair treatment scheduling, specialist referrals, lab cases, periodontal measurements, primary and mixed dentition, radiograph viewer integration and patient-reported history comparison. Prioritize by observed time lost and safety incidents. Bring any needed population-specific capabilities forward before treating that population in the product.

**Hospital expansion** • Reuse patient identity, memberships, schedules, encounters, clinical documents, billing and releases. Introduce departments, location transfers, order/result acknowledgements and cross-service tasks with care-team responsibility. Inpatient admissions, beds, medication administration, pharmacy inventory, insurance adjudication, imaging archives and operating theatre scheduling each need separate validation and integrations. Do not advertise inpatient readiness based on a dental pilot.

## Six screens worth testing with clinic staff

1. **Platform** — provision a group, review subscription and service health, delegate setup and approve support requests without entering a patient chart.
2. **Today** — list waiting, called, in chair and completed by clinician. Switch to calendar without losing date or branch. Show count, longest wait, flagged cases and connection age. Finance is permissioned.
3. **Chart** — fixed patient banner, alerts, reason for visit, history by date, current exam, dental map, plan, Rx and follow-up. Keep selection visible while scrolling.
4. **Review and sign** — full names, strengths and units, current warnings, print preview and a single explicit sign action. A saved draft is visibly distinct.
5. **Checkout** — accepted plan beside work actually delivered, amount due, payment, receipt, next appointment and return to queue.
6. **My care** — next visit, released summary, prescriptions, estimates, bills, receipts, personal entries, exports and access settings. Provide accessible HTML alongside PDFs.

Measure start-to-token time, median time for a returning prescription, reschedule errors, duplicate registrations, unsigned visits at close, follow-ups overdue and payment mismatches. Report percentiles by clinic with minimal telemetry. Avoid recording screen contents or individual prescription searches.
