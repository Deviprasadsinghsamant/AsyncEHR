# Care platform architecture and access

[Review](13-hospital-review.md) · [Delivery](18-implementation-plan.md) · Proposed, not deployed

## Decision

Extend the FastAPI modular monolith and React PWA. Keep the existing Firestore database and tenant prefixes. The PostgreSQL and streaming proposal in [06](06-architecture.md) is an alternative for a later capacity decision. Do not introduce a second source of truth, a second patient directory, a queue broker or a permanently running listener for the first pilot.

```mermaid
flowchart TD
  Staff[Desk, care team, ward and cashier] --> Gate[FastAPI identity and scope]
  Patient[Patient and delegate portal] --> Gate
  Owner[Organisation console] --> Admin[Provisioning and subscription policy]
  Admin --> Config[Facility settings and memberships]
  Gate --> Config
  Gate --> Visit[Scheduling, queue and encounters]
  Gate --> Hospital[Orders, admissions and finance]
  Visit --> Commit[Scoped transactional store]
  Hospital --> Commit
  Commit --> Events[Audit, durable tasks and outbox]
  Events --> Worker[Private scheduled worker]
  Worker --> Alert[Generic FCM alerts]
  Commit --> View[Token-only lane snapshots]
  TV[Paired TV] --> Display[Read-only display endpoint]
  Display --> View
```

Keep `/` as the website, `/admin` as the organisation console, `/desk` as reception, `/care` as the clinical workspace and `/portal` as the PHR. Preserve `/c/{code}/` and scoped links. Add staff workspaces under `/desk/settings`, `/nursing`, `/diagnostics`, `/wards`, `/pharmacy` and `/billing`, plus a separately bundled `/display`. Register every scoped route explicitly in FastAPI, the tenant path allowlist, React dispatcher, navigational helpers and deployment checks. Keep sensitive responses, shell redirects and device credentials out of service-worker caches.

## Ownership and boundaries

- A tenant is the authorised record-sharing boundary. The server resolves it from the existing route and scoped session. Organisation ownership confers administrative capabilities only. Never accept a document path, target namespace or author from a request body.
- A facility is a physical site with timezone, local business date, currency, departments and resources. A department groups services. A specialty selects clinical content. A service describes what can be booked, its duration, fee mapping, required resources and optional intake. A ward is a location with beds and staff assignments.
- An account authenticates a person. A practitioner has stable identity and a verified credential history independent of login and phone changes. A dated assignment connects a practitioner, facility, department, specialty, allowed services, work schedule and privileges. A clinician may have several assignments. Resource conflicts follow the practitioner across assignments within the tenant. No cross-tenant roster lookup.
- A patient has one tenant-local ID, facility identifiers and verified links to portal principals. Separate visit, referral, admission and financial account IDs share that patient ID. Do not combine two clinics merely because they have the same administrator, name or phone.
- Store instants in UTC with server-generated creation time. Retain original facility timezone, clinical occurrence time and business date where meaningful. Cross-midnight care continues under stable IDs. Preserve old IST records and date keys.

### Server authorisation

Evaluate authenticated account, tenant, facility membership, active duty, capability, object relationship, purpose, allowed fields and state on each request and before commit. Authorise the parent and every referenced child. Scope lists before pagination. Apply the same policy to exports, suggestions, previews, attachments and old routes. Start with deny by default and test substitution of object IDs per [OWASP API1](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/).

| Role template | Permitted by default in assigned scope | Excluded without a separate grant |
|---|---|---|
| Organisation owner | Create tenants, manage subscription, invite local administrators | Charts, prescriptions, ward census, result release |
| Facility administrator | Roster, rooms, feature settings, screen pairing, price lists | Clinical signatures or implicit access to charts |
| Reception | Identity resolution, schedules, arrival, routing, operational status | Free clinical text, results, prescriptions |
| Nurse | Assigned intake, observations, ward tasks, authorised administration records | Independent prescriptions, invoice adjustments |
| Clinician | Assigned care, permitted longitudinal history, consults, orders, sign within privileges | Other sites, unassigned drafts, unauthorised specialty actions |
| Diagnostic operator / verifier | Assigned orders and minimum identifiers / separately privileged verification | General chart browsing or automatic self-verification |
| Pharmacist | Authorised medication orders, dispensing and stock | Editing prescriber intent |
| Cashier / finance supervisor | Post and allocate payments / authorised adjustments and closing | Chart narrative, changing signed services |
| Patient / delegate | Own authorised visits and released documents within grant | Other tickets, unreleased notes, roles beyond grant |
| Paired display | Sanitised tokens for assigned lanes | Any staff or patient API |

Compose capabilities for a solo practitioner who also handles cash. Map existing grants explicitly, record changes and re-evaluate active sessions immediately after revocation. Separate credential verification from assignment creation. Coverage requires a named delegate, scope, start and expiry. Emergency access, if enabled, requires a named clinician, reason, time limit, audit alert and review. No tenant override. Record actor, facility, object IDs, purpose, action, revision and outcome for reads, releases, exports and writes. Keep clinical bodies and secrets out of operational logs.

Existing subscription restrictions should block new routine intake while preserving authorised ongoing treatment, results handling, record access and safe discharge. Define an emergency continuity procedure before offering acute services. Disabling a feature cannot orphan open work.

## Data contracts

Continue under `asyncclinic_v1/{tenant}/records`. Logical keys below use opaque, validated IDs. Store `schemaVersion`, `version` and `facilityId` where applicable. Keep tenant identity in the scoped store. Operational indexes contain only IDs, sort fields and status. Avoid unbounded lists of notes, files, shifts or entries on a parent.

| Logical records | Key and invariant |
|---|---|
| Facility, department, specialty definition, service, resource | Stable IDs, effective dates, immutable published revisions, retirement instead of destructive deletion |
| Membership, practitioner, assignment | Account-to-practitioner link, credential versions, authorised facilities and services, availability independent of access |
| Patient, identifier index, relationship, portal grant | Tenant patient ID, MRN uniqueness reservation per facility, many matches per mobile, scoped history access |
| Slot, appointment, occupied interval | Stable slot and appointment IDs, versioned reservations for practitioner, room, equipment and patient |
| Lane, ticket, active resource, display snapshot | Lane revision, immutable public token, ticket state, one active occupant per exclusive resource |
| Encounter, participant, draft, observation, signed document | Patient, care setting, assignment, pinned schema, independent draft and signature revisions |
| Order, work item, result version, follow-up | Order line ID, performer, owning team, report correction pointer, explicit acknowledgement |
| Admission, bed, movement, shift, medication event | One current bed claim per inpatient when bedded, contiguous occupancy history and accountable team |
| Account, tariff, charge, invoice, receipt, allocation, credit, refund | Integer currency units, immutable source reference and price snapshot, one posting per occurrence |
| Audit, command receipt, outbox, projection cursor | Unique event IDs, versioned readers, retry and reconciliation state |

Add typed repositories beside [storage](../backend/infrastructure/storage.py). For direct lookups use the current `get`, `get.many` and staged `Batch` writes. For lists add a **tenant-scoped, indexed, cursor-paged** adapter with matching SQLite semantics before using queries. Store document kind, facility, status, sort time and ID. Commit composite indexes for facility + provider + date, patient + encounter time, lane + state + rank, ward + bed status, owner + order status + due time and account + posting time. Exclude large clinical payloads from indexing. Do not add scans of the mixed records collection. Return bounded pages with stable ID tie-breakers and revalidate cursors against access scope.

### Request and event rules

Use typed `/api/v2` routers behind existing authentication and same-origin controls. Keep old endpoints only for explicitly compatible tenants. Separate role permissions from UI labels. Use one command per user action. Example for a queue start under the selected tenant path:

```json
{
  "request_id": "c10504a8-79ca-4315-b197-cd44ba1d4907",
  "ticketId": "t17",
  "expectedTicketVersion": 3,
  "expectedLaneVersion": 24,
  "assignmentId": "a2",
  "roomId": "room2"
}
```

1. Authenticate and check current scope. Look up a receipt by tenant, actor and request ID with a fingerprint over operation and canonical payload. Reuse an authorised identical result. Reject a changed payload under the same key.
2. Read affected documents and locks. Recheck membership, parent relationships, active status, expected revisions, state transitions, time and capacity inside the transaction. Stage writes until all reads finish. Firestore can retry callbacks under contention, as described in [transactions](https://firebase.google.com/docs/firestore/manage-data/transactions).
3. Atomically write authoritative state, uniqueness claims, critical projections, audit, durable work intent and receipt. A successful start returns ticket ID, encounter ID and new revisions. Navigate only on committed success. A timeout retries the same request ID or retrieves its receipt after reauthorisation.
4. Return 401 for missing sessions, 403 for disallowed actions, 404 for unavailable objects, 409 with a safe conflict code and refresh target, 422 with field errors, 429 with retry guidance. Preserve unsaved form state on conflicts. Never silently retry a changed user decision.
5. Deliver FCM and noncritical projections from a private worker with leases, bounded retries, deterministic event IDs, dead-letter review and replay. Recheck assignment, consent and grant at delivery. Ignore duplicate events, detect sequence gaps and rebuild stale projections. Never call external services from a transaction. Signing, occupancy and charging use authoritative facts even if a dashboard lags.

### Capacity and cost

The [Firestore quotas](https://firebase.google.com/docs/firestore/quotas) list one free database per project, 50,000 reads, 20,000 writes and 20,000 deletes per day, 1 GiB stored and a 1 MiB document limit. The application guard is lower. Track bytes before every write, page early and avoid [concentrated updates](https://firebase.google.com/docs/firestore/best-practices). Measure the pilot before choosing a larger deployment.

At 10 open hours, two TVs polling every 15 seconds make 4,800 requests. With one device authorisation read and one lane snapshot read per request this is **9,600 document reads/day**. Four lanes per screen would make that 24,000 reads before staff, patient, query, retry or background traffic. A 304 or unchanged version can save bytes while still costing reads. See [Firestore billing](https://firebase.google.com/docs/firestore/pricing). Refresh only visible pages during opening hours. Reuse a sanitised room-group snapshot if the measured fan-out justifies its writes. Keep medicine lookup local, cache only non-sensitive versioned assets, fetch KPIs on demand and never cache authorisation decisions across revocation.

Instrument reads, writes, retries, document bytes, request latency, Cloud Run instance time, storage, egress and model use per completed visit. A planning threshold at 70% of any available allowance triggers review, not interruption of care. Recheck actual pricing before rollout. Free operation cannot be promised for a hospital. If contention, occupancy correctness, recovery objectives, reporting joins or cost fail the [load and recovery gates](18-implementation-plan.md), compare a transactional SQL backend against measured requirements before expanding. Require a migration and budget decision before provisioning infrastructure.
