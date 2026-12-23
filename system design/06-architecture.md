# Architecture and performance budget

## Deployment decision

Start with a modular monolith on managed infrastructure. One codebase, a stateless HTTP service with streaming support, and a separately scaled worker process. Use managed PostgreSQL with standby and point-in-time recovery, private object storage for documents and images, and a static host for versioned public app assets. A responsive TypeScript web client plus an API in the team's supported language is sufficient. Use a connection pool, not a database connection per open tablet.

```mermaid
flowchart LR
  S[Clinic workspace] -->|Commands and reads| A[API and authorization]
  A -->|Scoped SSE| S
  P[Patient portal] -->|Account and releases| A
  O[Platform console] --> C[Subscription module]
  C -->|Entitlements| A
  C --> D[(PostgreSQL)]
  A -->|Domain rows + audit + outbox| D
  A -->|Authorized downloads| F[(Private files)]
  D -->|Leased jobs| W[Workers]
  W --> F
  W -->|Delivery state| D
  W --> M[Message and payment adapters]
  M -->|Verified callbacks| A
  D -->|Commit wake-up| A
```

Separate routes, credentials and data access for platform administration, clinic requests and patient releases. Keep module-specific tables behind their owners. Use an in-process service call for a transaction spanning arrivals, visits and reservations. Keep messaging, file conversion, reporting and third-party retries outside those transactions. Defer independent services until isolation or measured scaling demands it.

## What stays local

| Interaction | Local work | Network budget and authority |
|---|---|---|
| App shell, fonts, tooth geometry | Content-hashed static cache, lazy 3D load | Once per asset version. No patient overlays in cached assets. |
| Medicine, procedure and finding search | In-memory normalized token index, cached reference data as permitted | Zero search calls per key, click, miss or filter. One write for a new item. Current version checked at use. |
| Draft estimate | Recalculate locally when quantity or discount changes | Save a batch on pause or navigation. Server validates price, permissions, tax and totals at issue. |
| Tooth chart | Select, rotate, highlight and type in memory | Load with encounter, coalesce dirty changes into a versioned draft. No request for each rotation or selection. |
| Patient lookup | Normalize input locally | One scoped search on submit. Never distribute a clinic-wide patient directory. |
| Today | One branch/day bootstrap, update counts from events | One multiplexed stream per workspace. Refresh on gaps, reconnect or day rollover. |
| Visit history | Load summary and recent page, fetch older entries by cursor | No automatic download of every visit, PDF or radiograph. |
| PDF and public display | Reuse authorized issued file, send only token and destination to display | One render per document version, access check on every retrieval. |

## Catalogue protocol

1. After authentication, bootstrap returns the active tenant, scope, permission revision, server time and manifest of reference versions, including branch fees. Use a separate cache key for environment, tenant, visibility scope, user where personal, locale and schema version. Never read an old context into a new screen.
2. Default to memory on shared devices. On approved managed devices persist only permitted non-patient reference fields in IndexedDB. Never persist tokens, private notes, drug searches, charts or signed outputs there. Keep confidential fees memory-only unless device policy explicitly permits them. A new memory-only session needs a fresh download.
3. Cold start fetches one compressed authorized snapshot per needed catalogue. Build the index in a worker. For small lists a sorted prefix array is sufficient. Add token maps only if measured latency warrants them. Normalize text for searching while preserving original strength, units, punctuation and exact display. Cap results and offer explicit expansion.
4. Warm start compares bootstrap versions and reuses matching data. Once per 24 hours of continuous use or on foreground after expiry, revalidate via conditional GET if no fresh manifest was received. An unchanged response has no catalogue body. Coordinate tabs with a single-flight refresh. Jitter background checks. Do not delay a known invalidation until tomorrow.
5. After an addition, merge the canonical response immediately. Publish the new revision through the shared stream. Other clients request a compact ordered delta since their version including retirements. Apply only a contiguous delta to a staged index, atomically swap, then record version. If history expired, format changed or cache is corrupt, fetch a fresh snapshot. Never mark an entire version current from one edited row if other changes were missed.
6. If disconnected, show last update and allow local lookup only in an already authorized, unexpired session. No offline final issue, payment, booking or claim. At signing compare selected item versions, active status, patient safety revision, draft version and policy revision against authoritative data. An unrelated addition need not block a valid line. Fail closed on unavailable mandatory checks. Recheck accepted quote rules at invoicing.
7. On logout, tenant switch, role change or device revocation blank the screen, tear down streams, clear memory, delete user-scoped data and cancel pending responses. Guard in-flight callbacks with context IDs. An offline device cannot be remotely wiped instantly. Keep patient data out of durable web caches. See [OWASP browser storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html).

## Share live state efficiently

**Initial read.** Fetch board rows and the branch's committed stream cursor from the same consistent database snapshot. Start server-sent events (SSE) after that cursor using a same-origin authenticated connection. Writes travel by HTTP. Push minimal operational changes. A projection for public displays is separate from staff and clinician topics.

**Ordering.** A small per-branch counter, incremented under lock in the domain transaction, orders durable board changes. Each event has cursor, event ID, entity version and type. Use separate feeds for projections with different visibility, or send authorized no-op cursor advances. A tenant catalogue revision is independent. Wake application instances on commit and fetch durable changes once per active feed for distribution to authorized subscribers. A periodic server catch-up covers lost wake-ups. Never send the unfiltered event log to a client.

**Recovery.** Ignore duplicates, detect a gap and replay from the last applied cursor. If outside retention, fetch a fresh board. Recheck membership during streams and terminate on revocation. Back off reconnects with jitter. If streaming is blocked, use a visible-tab-only conditional board refresh, initially every 30 seconds, with a stale indicator and immediate refresh after commands. Avoid refreshing every widget independently.

**Saving.** Keep dirty fields in memory, show saving/saved/failed, coalesce edits after a pause and checkpoint during continuous typing, for example every 30 seconds while dirty. Flush before sign, context change or navigation. Warn on unresolved conflicts. Never overwrite another clinician's work silently. A sign request can include the last patch with its expected version when review covers exactly that content.

## Worked operating budget

Planning scenario, not measured capacity. Assume 100 branches, 10 providers per branch, 30 visits per provider per day, 3 medicine selections per visit and 8 typed characters each. Assume 1,000 active app sessions over a 10-hour day and 200 persistent approved caches needing full refresh. Keep separate counters for requests, bytes and business transactions.

| Calculation | Naive | Proposed |
|---|---:|---:|
| Search requests for 90,000 selections | 30,000 × 3 × 8 = 720,000 | 0 |
| Catalogue full response bytes at 250 KB compressed | 1,000 cold loads = 250 MB | 200 × 250 KB = 50 MB plus deltas and manifest metadata |
| Queue polling or stream opens, continuously connected, no retries | 1,000 × 36,000 / 5 = 7,200,000 polls | 1,000 stream opens plus actual events and heartbeats |
| Core writes if 12 per visit, including saves | 360,000 | 360,000 before retries, about 10/s average and 100/s at a modeled 10× peak |

These are independent examples. A stream open is not the full cost. For 6 board events per visit and 10 listeners per branch, expect 1.8 million deliveries. At 300 bytes each that is 540 MB before framing, keepalives and reconnects. A shared-device fleet may need all 1,000 downloads. Measure query count, compressed egress, active connection minutes, database CPU/IO, retries, document pages, image storage, identity checks and paid messages by tenant. Compare monthly fixed costs plus unit costs × measured usage, divided by completed visits. Cap paid retries and suppress redundant reminders before adding infrastructure.

## Proposed acceptance targets

- On the lowest supported tablet with 10,000 variants, p95 input-to-results under 50 ms and zero requests attributable to typing. Measure cold index build separately.
- At the modeled workload, p95 board visibility within 2 seconds of commit, p95 queue claims under 500 ms and p95 ordinary reads under 400 ms in-region. Measure client and server times separately. Monitor p99 and error rates too.
- Test 1,000 streams with 100 writes/s, uneven branch load, reconnections and report exports. Compare the same visit mix and completed visits/minute with remote-search baseline. Require no loss in completed throughput, no missing accepted writes and no duplicate effects. See [pilot tests](10-delivery.md).
- Investigate slow query plans first. Scale out API instances for connection pressure, workers for backlog, add a broker for excessive multi-instance fan-out, replicas for stale-tolerant reports and isolated tenant databases for residency or noisy neighbors. Keep signing, money and dispatch on authoritative reads.
