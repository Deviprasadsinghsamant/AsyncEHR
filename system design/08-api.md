# API and event contracts

Illustrative HTTP surface under `/v1`. Use authenticated same-origin sessions. Bind tenant and permitted branches on the server. Check roles, relationships, field visibility, current subscription policy and relevant record version on every operation. Keep phone numbers and patient content out of URLs, analytics and error text. Return private clinical responses with `Cache-Control: no-store`. No public file bucket.

## Routes by screen

| Intent | Method and path | Contract |
|---|---|---|
| Set up subscription | POST /platform/tenants, PATCH /platform/subscriptions/{id} | Plan revision, region, limits and audit. No patient fields. |
| Today | GET /workspace?branch=…&day=… | Scoped actor, server time, agenda, board cursor, counts, visible rows, manifest, permitted finance summary |
| Live | GET /board/events?branch=… | SSE from cursor via Last-Event-ID or initial cursor parameter. Expired cursor requires snapshot. |
| Registration | POST /patients/search, POST /arrivals | Masked candidates. Arrival accepts one of new name and phone, provisional details or confirmed patient reference, plus optional booking. |
| Book or move | GET /availability, POST /appointments, POST /appointments/{id}/move, POST /appointments/{id}/cancel | Validate time and resources on write. Return revised booking and next-visit summary. |
| Dispatch | POST /queue/claim, POST /queue/{id}/transitions | Call next or submit start, defer, recall, transfer, priority, leave or finish. Return affected versions. |
| Chart | GET /patients/{id}/timeline?after=…, GET /encounters/{id}, PATCH /encounters/{id}/draft | Scoped pages, safety revision, chart events and note patches. Batch changes with client operation IDs. |
| Catalogue | GET /catalogs/{kind}?since=…, POST /medicines, POST /medicines/{id}/retire | ETag, snapshot or delta with tombstones. Validate canonical variant and privilege. |
| Prescription | POST /encounters/{id}/rx-drafts, PATCH /rx-drafts/{id}, POST /rx-drafts/{id}/review, POST /rx-drafts/{id}/sign, POST /prescriptions/{id}/cancel | Review binds content and safety inputs. Sign once. Replacement draft references prior issue. |
| Dental and billing | POST /plans, POST /quotes, POST /quotes/{id}/accept, POST /completions, POST /invoices | Price snapshots, line-level acceptance and consent evidence references. |
| Settle | POST /payments, POST /refunds, POST /credit-notes, GET /reports/day-close | Cash or verified capture, allocations, normalized status and document references |
| Delivery | POST /releases, GET /documents/{id}/content, POST /tasks/{id}/acknowledge | Check release or workforce authorization, log retrieval and task acknowledgement. |
| PHR | GET /me/subjects, GET /me/subjects/{grant}/records, POST /me/requests, POST /me/entries, POST /me/shares, DELETE /me/shares/{id} | Resolve account and current grant, filter to released versions, track personal sharing and revocation. |

## Retry and error behavior

Use a new `Idempotency-Key` per logical command, retained across timeouts. Scope to tenant, actor and operation. Compare normalized request digest and input version. After access checks, return the prior outcome for an identical retry **before** rejecting a now-stale version. Store minimal result references and reauthorize reads. Reject key reuse with a different body. Keep key records at least for the supported retry window. Permanent business uniqueness protects signed and financial effects after expiry.

Use `If-Match` for updates, `412` when the supplied version is stale, `409` for domain conflicts, `422` for invalid input, `403` for a denied capability, `404` for inaccessible resource IDs, `429` with retry guidance and `503` for temporary unavailability. A failed write never implies success. Issue `202` plus status reference for work still pending. Only retry transient errors with bounded backoff and jitter.

### Walk-in

```http
POST /v1/arrivals
Idempotency-Key: example-arrival-17
Content-Type: application/json

{"branch":"b1","newPatient":{"name":"Example Patient","phone":"+12025550117"}}
```

```json
{"entry":"qe17","patient":"p17","identity":"provisional","token":"A17","state":"waiting","version":1,"cursor":482}
```

If a candidate requires review, return `409 MATCH_REVIEW` with a scoped case reference and permit explicit provisional creation. Never auto-link a chart.

### Catalogue delta

```json
{"kind":"medicines","from":41,"to":43,"upsert":[{"id":"m7","version":3,"name":"Demo variant A","form":"example","active":true}],"retired":["m2"]}
```

Abbreviated fictional payload. Production rows include the [clinical variant fields](04-clinical.md). A conditional fetch returns `304` if unchanged, a full snapshot if the requested base is unavailable, or a contiguous delta. Scope ETags to the actual authorized representation.

### Signing conflict

```http
POST /v1/rx-drafts/d9/sign
If-Match: "7"
Idempotency-Key: example-sign-d9-7
Content-Type: application/json

{"review":"rv22","patientSafetyRevision":11,"selectedVersions":{"m7":3}}
```

```json
{"code":"REVIEW_REQUIRED","changed":["medicine:m7"],"action":"refresh_and_review","requestId":"req5"}
```

This `409` creates no issued record. Refresh affected data and review again with a new key. A successful signature returns `201` with prescription ID, status and document job, even when the renderer is offline.

### Event delivery

```text
id: 483
event: queue.changed
data: {"entry":"qe17","version":2,"state":"called","provider":"dr1","token":"A17"}

```

Send enough authorized state for the board to update without a follow-up read per event. Never forward the staff payload to the waiting room. Internal events include AppointmentMoved, CatalogueChanged, PrescriptionSigned, WorkCompleted, PaymentPosted and ReleaseRevoked. Include immutable event ID, aggregate ID, tenant, version, time and correlation ID. Workers fetch protected details only within their assigned scope.
