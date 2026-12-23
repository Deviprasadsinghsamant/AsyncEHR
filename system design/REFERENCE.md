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

Use the [source map](../README.md), [workflow guide](../WORKFLOWS.md) and [deployment runbook](../DEPLOYMENT.md) for the running application. The design documents describe a broader roadmap. This release targets one dentist and one chair in Asia/Kolkata. The operator controls one clinic namespace per deployment. Test tenant isolation before expanding.

React owns the three browser entry points. The backend serves generated assets, accepts same-origin commands and controls Firestore access. The medicine catalogue is in memory for the clinician workspace. Search has no network dependency. Browser caches hold static app files only. Report upload is a separate, authenticated operation tied to an open request. FCM is opt-in and delivers generic alerts from server-side jobs.

Keep synthetic records in SQLite and the local Firestore emulator. Repeat the [delivery checks](10-delivery.md) when changing permissions, schemas, clinical content, billing or deployment settings.
