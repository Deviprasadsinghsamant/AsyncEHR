# Multi-doctor scheduling, personal queue status and waiting-room TV

[Architecture](14-care-platform.md) · [Clinical handoff](16-specialty-encounters.md) · [Phase 3 operator guide](../ORGANISATION.md#phase-3--waiting-room-and-patient-queue)

The local implementation uses `POST /api/v2/display/challenge` for the browser challenge, `POST /api/v2/display-pairings` for approval, `POST /api/v2/display-claims` for exchange and `GET /api/v2/display-devices` for management. Arrival and recall use the existing desk command with an expected lane revision. The public board and private patient view both read the saved lane projection. Nursing intake is scheduled for Phase 4.

## Resource calendars

A published session binds a facility, practitioner assignment, service, room or eligible room pool, shift window and duration. Block leave and maintenance before publishing. Staff can choose a named doctor or use next available within a service. Show the selected doctor before confirmation. Initially bind the appointment to a named provider and room. Pooling unassigned walk-ins is a later option with the same exclusive start checks.

1. Staff publish online slots from the roster. Portal users filter by facility, specialty, doctor and date. Return only available slots and public clinician details. A doctor label is never a booking key.
2. Reserve by slot ID and publication revision. Resolve the patient from the current grant. Validate active assignment, service, leave, resource capacity and all overlapping commitments. Staff and portal share this command. Private staff bookings need not be publicly listed.
3. Use half-open intervals `[start, end)` including configured setup and cleanup time. In the pilot, use the existing 15-minute grid and one bounded reservation map per resource per local day. Claim every covered cell transactionally for practitioner, patient, room and required equipment. Use a consistent timezone for the same resource across facilities, split at day boundaries, and reject unsupported intervals. Lock a resource revision when moving or shortening sessions.
4. Rebooking reads both old and proposed reservations. Replace all claims, booking version, history, patient reference and notification intent in one commit or leave the old slot intact. Cancellation releases only its own future claims. Changes to a roster with bookings create a reallocation worklist. No automatic reassignment without notification and staff review.
5. A scheduled appointment has no active TV token until check-in. Check-in and walk-in use the same arrival service. Accept name, mobile and optional age for normal walk-ins. Keep ambiguous identities with reception. A second concurrent arrival for the same appointment must return the existing ticket or a conflict, never allocate another number.

### Endpoints under the scoped `/api/v2` prefix

| Contract | Response or effect |
|---|---|
| `GET /slots?facility=&service=&provider=&day=` | Public booking fields for a signed-in patient, revision and opaque slot IDs |
| `POST /sessions/publish`, `POST /bookings`, `POST /bookings/{id}/move` | Validate session, assign or exchange capacity claims, return booking ID and revision |
| `POST /arrivals` | Resolve appointment or walk-in, create ticket, route to intake or waiting, return printable slip |
| `GET /desk/lanes?facility=&day=&cursor=` | Permitted service lanes, revision and operational fields only |
| `POST /tickets/{id}/{action}` | Strict action enum, expected versions, server-side transition and audit |
| `GET /me/queue` | Authenticated patient’s active tickets with position and current token in each authorised lane |
| `POST /display-pairings`, `POST /display-claims`, `POST /display-devices/{id}/revoke` | Staff approval, single-use device exchange and revocation |
| `GET /display/board` | Screen-scoped allowlist projection, server time, expiry and revisions only |

## One source of queue order

A lane is a named service session with a unique visible prefix within the facility, such as A or B. Default to one lane per clinician per session. Persist a stable ticket ID, original check-in, service date, allocation sequence, current lane, eligibility time, appointment and patient references, revision and optional encounter. Use an atomic prefix/day counter. Issue A01 … A99, A100 without wrap. Prevent reuse while an old token is active, including over midnight. Carry unresolved tickets forward visibly for staff handover and keep their original token and date. Never renumber waiting people after a priority change.

Maintain a bounded, versioned lane head containing the active reference and minimal ordered eligible ticket references. Full tickets live separately. For the initial pilot cap the queue projection at a tested size, alert before capacity and open an overflow lane or use downtime intake if exhausted. Do not silently truncate ranks. Commit the authoritative head and corresponding sanitised snapshot in the same scoped transaction. All TV and portal positions use that revision. No ranking by subtracting token numbers.

| Action | From → to | Rules |
|---|---|---|
| Check in | Booked or walk-in → Intake or Waiting | Assign token once. Intake awaiting vitals is not yet ranked. |
| Complete intake | Intake → Waiting | Record observations or the authorised bypass reason. Urgent escalation is available in either state. |
| Start visit | Waiting → In consultation | One click checks assignment and identity state, claims practitioner, patient and room, creates or resumes encounter, publishes current token and opens chart. |
| Defer / return | Waiting → Deferred → Waiting | Retain token, reset eligibility to return time, record reason. Pending urgent cases require clinical review. |
| Return from care | In consultation → Waiting | Only responsible clinician or authorised cover. Pause encounter, retain draft, free active resources and capture reason. |
| Transfer line | Waiting or Deferred → target lane | Move both lane heads atomically. Same facility keeps unique token. Record handoff and new eligibility time. After clinical work, use a linked referral instead. |
| Finish / mark left | Active → Completed or Left | Release claims once, update booking, remove from display. Unfinished documentation remains assigned. No automatic signature, payment or result release. |

Map legacy Called to a reserved state until started or returned. The normal workflow has no separate Call or Open chart step. Allow an explicit **Recall token** for display repetition without starting another encounter. A patient can have multiple same-day visits, but only one active face-to-face outpatient consultation. A separate consulting clinician on an inpatient team uses a linked consult, not another chair claim.

Select only eligible Waiting tickets. Sort by staff-raised urgent flag first, then priority, then eligibility time, then sequence and stable ID. Record priority changes, acknowledgement and intentional out-of-order starts. Keep unacknowledged escalations on the clinical worklist and use the facility's immediate human escalation procedure even when notifications are delayed. Do not automate urgency from an AI model or a TV ranking.

**Position** is the one-based index in that ordered waiting list. **People ahead** is position minus one and excludes the person already in consultation. Show no number for intake, deferred, transferred-out, completed or currently serving. Explain when a position may change. Show current token separately and no guaranteed time. The doctor can see full operational details within scope.

## Waiting-room product

[Open the interactive queue study](queue-study.html) in a local browser. Switch between six fictional snapshots to compare both views. The controls are for design review and will not appear on a paired TV.

### TV route and patient view

```text
Riverside · Outpatient reception                       Updated 10:42:15

ROOM        NOW SERVING          WAITING IN ORDER
02          B14                  B18     B16     B17     B19
04          A09                  A10     A11
06          Available            —

Please keep your token. The order may change.
```

```text
Your visit · Room 02             Token B17
Now serving B14                  Position 3 · 2 waiting ahead
Updated 10:42:15                 Order may change
```

The optional second page of a long line shows rank ranges, for example 6–10, while the current token stays fixed. Render all waiting tokens in bounded rotating pages when local policy permits. Otherwise show a shorter preview and direct patients to the portal or reception. Support a printed slip for anyone without a login. No patient search by short token. Never expose identities of neighbours to the portal.

Build `/display` as a dedicated responsive landscape and portrait view. Use large high-contrast tokens, room numbers, visible status text, optional locally enabled chime on a new start event, a manual fullscreen control and multilingual labels. Keep the active room visible during rotation. Deduplicate sounds by event ID. No audio on initial load or reconnect. For sensitive services use neutral room aliases or disable public display. No patient names, phone suffixes, visit reasons, priority markers, diagnoses, appointment times, identifiers, specialty labels or free text. A clinician public label is optional only with facility approval.

### Pairing and failure behaviour

- Open the facility's `/display` on the TV. It obtains a short-lived opaque device challenge and shows a pairing code. An authorised staff member enters this code **on their own device**, confirms the site, room group and TV, then approves. Rate-limit attempts, bind approval to the original challenge, expire in five minutes and consume once. Codes alone cannot fetch a board.
- Exchange the challenge for a dedicated random credential in a Secure, HttpOnly, SameSite cookie with tenant-specific name and restricted path. Store its digest, allowed lanes, expiry and revocation state. Require re-pairing after expiry or revocation. Don't put credentials in links, local storage or logs. No staff session on the TV. Screen cookies never authenticate non-display routes.
- Derive scope from the paired device, never browser-supplied lane IDs. Return only a separately defined response model, for example `{asOf, expiresAt, rooms:[{room, current, waiting, revision}]}` with validated room aliases and token formats. No staff DTO reuse. Serve with `Cache-Control: no-store` and no third-party scripts.
- Refresh immediately on open and reconnect, then every 15 seconds with jitter during sessions. Stop when hidden. Show last confirmed update and a stale warning after 30 seconds. Blank tokens at 60 seconds or earlier expiry, on visibility resume pending refresh, or immediately after an authorisation failure. Use a local monotonic watchdog independent of network requests, ignore late responses and back off during failure. Blank closed sessions. Staff can revoke a lost screen centrally. A frozen TV needs physical switch-off as part of the downtime procedure.
- For patients, refresh only while queue status is open with an active ticket. Acknowledge changes in plain language. A push may invite the user to reopen the app but must contain no chart or queue details. Closing a visit must not reveal a later patient's token to a former attendee.

### Acceptance example

At a single revision B14 is in care, B15 deferred, B16 and B17 waiting, B18 prioritised and B19 waiting. Desk, TV and B17's portal agree on the order above. Promote B19 and B17 becomes fourth. Start B18, then drop the network. B17 sees a stale notice, never a guessed advance. Revoke the screen, restore network and confirm it returns only to pairing. Verify that a second doctor in room 4 can work throughout without a revision conflict in room 2.
