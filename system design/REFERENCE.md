# Engineering reference for future work

Start at [README](README.md). This workspace began with a design request. Treat examples, performance targets and pilot defaults as proposals. Record approved changes here and update dependent specs and tests together.

| Keep true | Read | Test |
|---|---|---|
| The platform runs subscriptions. A tenant controls chart access. A portal account can represent several people only by explicit grant. | [Access](02-access-phr.md) | A02, A10, A11 |
| A name and phone create a queue token. A phone never selects a chart by itself. | [Flow](03-clinic-day.md) | A01–A05 |
| Booking, arrival, encounter, signing, checkout and settlement have independent lifecycles. | [Schema](07-data.md) | A03, A04, A08, A09 |
| Preserve patient side, coding system, dentition and site across every display mode. | [Clinical](04-clinical.md) | A06, A15 |
| No search API for medicine typing. Preserve distinct variants, recheck at sign and never edit signed text in place. | [Architecture](06-architecture.md) | A07, A08 and performance experiment |
| No financial side effect from a proposed procedure, reprint or request retry. | [Billing](05-billing.md) | A09, A14 |
| Authorize every channel. Durable state wins after reconnect. | [API](08-api.md) and [operations](09-operations.md) | A10–A14 |

## Implemented pilot

Use the [source map](../README.md), [workflow guide](../WORKFLOWS.md) and [deployment runbook](../DEPLOYMENT.md) for the running application. The current service supports a default clinic and scoped clinic namespaces. Scheduling defaults to a single chair. Parallel outpatient care is an explicit clinic-level opt-in. Both use Asia/Kolkata. Test tenant isolation before expanding.

React serves a public product site and separate desk, clinician, patient and organisation workflows. The backend serves generated assets, accepts same-origin commands and controls Firestore access. The medicine catalogue is in memory for the clinician workspace. Search has no network dependency. Browser caches hold static app files only. Report upload is a separate, authenticated operation tied to an open request. FCM is opt-in and delivers generic alerts from server-side jobs.

Keep synthetic records in SQLite and the local Firestore emulator. Repeat the [delivery checks](10-delivery.md) when changing permissions, schemas, clinical content, billing or deployment settings.

## Next development sequence

Read the [hospital review](13-hospital-review.md) before changing a clinical or administrative role. [Phase 1 setup](../ORGANISATION.md#phase-1--team-and-services) adds a tenant-scoped directory with separate setup privileges. Keep the Doctor and Facility admin roles out of legacy clinical and booking APIs. [Phase 2](../ORGANISATION.md#phase-2--parallel-outpatient-care) uses `backend/scheduling/roster.py`, `calendar.py`, `lanes.py` and `encounters.py`. Use `tests/test_outpatient.py` for the critical local workflows. [Phase 3](../ORGANISATION.md#phase-3--waiting-room-and-patient-queue) uses `backend/api/displays.py`, `backend/scheduling/visibility.py` and the standalone `frontend/src/display` bundle. Keep the TV model free of patient and staff identifiers. See `tests/test_display.py` and `frontend/tests/display.test.js`. [Phase 4](../ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake) uses `backend/api/outpatient.py`, `backend/clinical/forms.py`, `intake.py` and `referrals.py` with the shared React visit editor and the nursing workspace. See `tests/test_clinical_phase.py`. [Phase 5](../ORGANISATION.md#phase-5--diagnostics-and-billing) uses `backend/api/operations.py`, `backend/operations`, `backend/billing/accounts.py` and `frontend/src/operations`. Order and account reads use `/api/v2/operations/read`. Mutations use `/api/v2/operations` with request IDs. Review `tests/test_operations.py` for H08 and H09. [Phase 6](../ORGANISATION.md#phase-6--inpatient-foundation) uses `backend/api/wards.py`, `backend/wards` and `frontend/src/wards`. For `/api/v2/wards/read` and `/api/v2/wards` preserve the [tenant and service release checks](20-production-review.md). See `tests/test_wards.py` for H10. [Phase 7](../ORGANISATION.md#phase-7--inpatient-continuity) uses `backend/wards/care.py`, `medicines.py` and `transition.py`, with the existing diagnostics, finance and patient document boundaries. See `tests/test_inpatient_continuity.py` for H11 and H12. Keep ward and pharmacy workflows synthetic pending operational review. [Phase 8](19-partner-modules.md) uses `backend/api/expansion.py`, `backend/expansion` and `frontend/src/expansion`. Keep hospital routes disabled by default outside the local fictional clinic. See `tests/test_expansion.py` for H15–H18. Update implementation status after each verified slice.
