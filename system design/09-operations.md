# Safety, privacy and operations

These are engineering controls and proposed operating procedures. Assign a clinician lead, privacy owner, finance reviewer and on-call engineer before a real pilot. Applicable legal duties depend on location, agreements, data flows and product use. Obtain local review of prescribing, credential verification, patient access, minors, tax, retention, breach response, hosting and any decision-support functionality.

## Controls that travel with the data

| Risk | Required design behavior | Evidence |
|---|---|---|
| Cross-clinic exposure | Server resolves tenant from authenticated membership. Deny by default across API, background work, streams, reports, object keys, signed file delivery and caches. No platform superuser chart browser. | Two unrelated tenant fixtures, negative access suite and role-revocation test |
| Shared phone or device | Independent identity confirmation, scoped proxy, secure recovery, named staff sessions, rapid lock, reauthenticate sensitive actions, clear state on context change | Shared-number drill, lost tablet drill and sign-out test including browser Back |
| Privileged access | MFA for staff, stronger verification at signing and role change, time-limited support access only after documented approval. Emergency clinical access requires an eligible actor, reason, narrow scope, notification and retrospective review. | Access report with approver, expiry, records accessed and post-review |
| Exposed data | Transport encryption, managed keys for databases, objects and backups, restricted secret manager, rotation and separate production identities. Never use live records in development. | Storage configuration, access reviews, synthetic test data and recovery drill |
| Browser abuse | Secure HttpOnly SameSite sessions, CSRF protection, strict content security policy, output encoding, rate limits and session revocation. No advertising or session replay on clinical surfaces. | Security tests, dependency review and incident response exercises |
| Unsafe files | Quarantine, type and size checks, malware scan, approved viewer or safe derivatives, restrict metadata exposure. Maintain originals with provenance. | Unauthorized and malformed file tests, scan failure remains blocked |
| Misleading patient copy | Release exact signed version, display amendments and withdrawal notices, log downloads, stop future access on revocation | Verify old download behavior, notifications and corrected portal state |
| Lost clinical work | Named owner and backup for every critical task. Track assignment, acknowledgement, action and closure separately. Review open items at handover. | Simulate a failed reminder, an absent doctor and a corrected prescription |

Reference checks include [OWASP tenant isolation](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html), [logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) and [file uploads](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html). Test against the actual deployed controls.

## Audit, retention and disclosure

- Record successful and denied reads of sensitive data, changes, releases, exports, merges, consent changes, signing, printing, billing corrections, staff grants and support activity. Capture tenant, branch, actor, subject reference, action, purpose, result, timestamp, request ID and affected version. Keep content in protected version history. Write critical audit and mutation atomically. Ensure read audit is durably accepted before returning sensitive content.
- Use an append-only audit writer and a separately administered tamper-resistant archive. Restrict viewers and audit their access. Alert on bulk downloads, unusual access patterns, repeated denials and expired credentials. Review high-risk events with a named owner.
- Keep diagnostic logs separate. Exclude patient names, phone, URLs containing identifiers, request bodies, notes, secrets, tokens, images and medicine searches. Use low-cardinality metrics. Protect opaque identifiers as sensitive when linkable.
- Maintain a region and record-type retention schedule covering signed records, attachments, pending invites, support cases, audit, personal entries, exports and backups. Check holds before disposal. Honor applicable access and correction processes. Record deletion evidence and reapply revocations and disposal manifests after restore.
- For suspected disclosure, isolate access, revoke affected sessions and links, preserve evidence, assess scope and activate the region-specific notification plan. Document remediation and verify closure. Do not assume one country's notification deadline applies everywhere.

## Availability and recovery

Proposed pilot objectives are 99.9% monthly availability for check-in and chart access, recovery point within 5 minutes and recovery within 60 minutes for the agreed outage scenarios. Set separate goals for external messaging and document rendering. Confirm budget and prove objectives by restoring a realistically sized tenant, including objects and access policies.

Use redundant app instances, managed standby, encrypted base backups and continuous transaction log archiving. Version private objects, independently protect backups and keep regional copies only where approved. Restore into isolation. For one tenant, extract and validate its rows and objects before selective recovery. Never roll back unrelated tenants. Reconcile counts, signed documents, cash postings, permissions, outbox and external provider states before enabling workers. Conduct scheduled restore and failover drills and after major storage changes.

| Incident | Immediate action | Resume when |
|---|---|---|
| Clinic network or backend unavailable | Show last sync and stale state. Freeze shared writes. Switch to the approved numbered downtime log, single queue coordinator and local clinical safety procedures. Never issue from stale web data. | Designated staff match identities, enter downtime events with original times and source IDs, reconcile payments and obtain clinical review. |
| Stream disconnected only | Show delay, conditional refresh, server-confirm every action | Cursor caught up or authoritative reload complete |
| Rendering unavailable | Preserve signed source, display pending print and retry same job. Use approved contingency for time-critical documents. | Check original issue IDs and content before distribution |
| Gateway outcome uncertain | Keep pending. Check provider status and shift exception list. Avoid asking for another charge while unresolved. | Matched provider event or reviewed resolution |
| Reminder worker delayed | Alert on oldest pending age, use manual cover for urgent tasks, suppress stale notices | Revalidate schedule, channel and consent before replay |
| Invalid deployment | Stop rollout, disable affected writes, retain audit, roll back compatible application version | Migrations, restored data and active clients pass smoke and integrity tests |

Use the [SAFER contingency planning guide](https://www.healthit.gov/wp-content/uploads/2025/06/SAFER-Guide-2.-Contingency-Planning-Final.pdf) for clinic exercises. Agree who owns paper records and secure disposal. Rehearse a full shift including a patient already in the chair.

## Service ownership

Track p50/p95/p99 latency, failed commands, active streams, event lag, DB lock waits, pool saturation, oldest job, duplicate suppression, failed releases, unsigned work, reminder misses, unresolved captures, restore age and cost per visit. Page immediately on suspected isolation failure, lost writes or duplicate financial effects. Define escalation thresholds for other metrics after baseline. Deploy with backwards-compatible migrations, tenant flags, staged rollout and rollback rehearsal. Avoid cutting over every clinic simultaneously.
