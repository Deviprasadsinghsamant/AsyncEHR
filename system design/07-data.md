# Relational design

Use PostgreSQL. This is a logical schema and a list of constraints for migrations. Names below omit repeated fields. Use opaque IDs, non-null tenant IDs on tenant rows, branch where relevant, timestamps with zone, actor, provenance and a monotonically increasing row version on editable aggregates. Keep clinical effective time distinct from system entry time. Keep historical snapshots independent of mutable master data.

```mermaid
erDiagram
  TENANT ||--o{ BRANCH : operates
  TENANT ||--o{ PATIENT : registers
  PATIENT ||--o{ CONTACT_LINK : uses
  CONTACT ||--o{ CONTACT_LINK : serves
  ACCOUNT ||--o{ ACCESS_GRANT : holds
  PATIENT ||--o{ ACCESS_GRANT : authorizes
  PATIENT ||--o{ APPOINTMENT : books
  BRANCH ||--o{ ENTRY : queues
  APPOINTMENT o|--o{ ENTRY : arrives
  PATIENT ||--o{ ENTRY : joins
  ENTRY ||--o| ENCOUNTER : starts
  ENCOUNTER ||--o{ FINDING : records
  ENCOUNTER ||--o{ PRESCRIPTION : issues
  PRESCRIPTION ||--|{ RX_LINE : contains
  MEDICINE_VERSION ||--o{ RX_LINE : identifies
  PATIENT ||--o{ PLAN : considers
  PLAN ||--o{ PLAN_ITEM : proposes
  PLAN ||--o{ QUOTE : prices
  PLAN_ITEM o|--o{ COMPLETION : fulfills
  ENCOUNTER ||--o{ COMPLETION : delivers
  COMPLETION ||--o| INVOICE_LINE : bills
  INVOICE ||--|{ INVOICE_LINE : contains
  INVOICE ||--o{ ALLOCATION : receives
  PAYMENT ||--o{ ALLOCATION : funds
  PAYMENT ||--o| RECEIPT : acknowledges
```

## Table families and high-value keys

| Owner | Principal tables and fields | Invariant or access path |
|---|---|---|
| Platform | subscriber, tenant, plan_version, subscription, entitlement_revision, provider_event, support_grant | Unique provider + provider account + event ID. Separate billing database role. |
| Workforce | branch(zone, currency), principal, membership, branch_scope, role_permission, practitioner, credential(validity, status), resource(kind, location) | Active seat and scope checks on writes. Model chair and clinician as distinct resources. |
| Registration | patient(local_number, display_name, identity_status, safety_revision), identifier, contact, patient_contact(relationship, verified_at, valid_to), match_case, identity_link | Unique local number per tenant. Indexed normalized phone lookup within tenant, non-unique. For encrypted phones use a managed keyed lookup index with rotation support. |
| Portal | account, invitation, access_grant(subject, scopes, evidence, expiry, revoked_at), release(document_version, audience, status), consent(purpose, version), preference | Tenant-scoped patient FK for every grant. Separate personal_entry and personal_share stores with explicit recipient and provenance. |
| Calendar | appointment(patient, branch, start, end, zone, revision, state), reservation(resource, occupied_range, active), appointment_change | Index branch + start, patient + start, active resource range. Preserve before/after and move reason. |
| Flow | token_series, queue_entry(day, sequence, arrival, provider, chair, state, urgency, reason_ref, appointment?), queue_transition, dispatch_policy, board_cursor, board_change | Unique branch + day + token. Index active lane + urgency + arrival. Unique live entry per linked booking and per patient per branch for pilot. |
| Clinical | encounter(entry, patient, provider, start, end), note_version, allergy, current_medication, observation, diagnosis, attachment, consent_evidence, task(owner, due, acknowledged, resolved) | Unique encounter per entry. Index patient + effective time + ID, owner + unresolved due time. Increment safety revision with relevant changes. |
| Dental | finding_event(patient, encounter, site_system, site_code, surfaces, finding_code, text, supersedes), treatment_plan, plan_item, procedure_site, completion | Index patient + site + recorded time. Separate procedure-site children from billable quantities. |
| Medicines | medicine(stable_id, status), medicine_version(variant, strengths, form, source), alias, ingredient, favorite, catalog_revision, catalog_change | Unique canonical variant key per tenant, version append-only, tombstones in ordered change feed. |
| Signing | rx_draft, prescription(encounter, signed_snapshot, signer, signed_at, replaces), rx_line(variant_version, directions), review_evidence, status_event | Unique issued result for a draft version. Keep original text, check outcomes and signature evidence. |
| Pricing | procedure, fee_version(scope, validity, unit_minor, currency, tax_class), quote_version, quote_line, acceptance | Unique price by procedure, scope and effective instant. Accepted lines reference exact quote version. |
| Finance | invoice, invoice_line(completion), credit_note, payment, payment_event, allocation, refund, receipt, posting, shift_close | Unique billed completion, capture reference and receipt per payment. Append postings. Index branch + posting time + currency. |
| Operations | document_version, number_series, audit_event, request_dedup, outbox, job_attempt, reminder_intent | Unique source version + document type for each canonical output, unique job business key. Index pending jobs by due time. |

## Database enforcement

Use composite foreign keys such as `(tenant_id, patient_id)`, even with globally unique IDs. Include patient in composite links where a child could otherwise refer to another patient's encounter, invoice or document. Deny cross-tenant queries in the application and use [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) as an additional boundary. Use transaction-local trusted tenant context, a non-owner role without bypass privileges, forced policies and explicit write checks. Reset pooled state, reject missing context and test background workers and exports. Maintain branch and care authorization independently.

Illustrative migration fragments, assuming non-null keys, valid references, UUID resources, a nonempty half-open timestamp range and support for btree_gist. See [range exclusion constraints](https://www.postgresql.org/docs/current/rangetypes.html).

```sql
ALTER TABLE reservation ADD CONSTRAINT no_resource_overlap
  EXCLUDE USING gist (tenant_id WITH =, resource_id WITH =, occupied_range WITH &&)
  WHERE (active);

CREATE UNIQUE INDEX one_provider_in_care
  ON queue_entry (tenant_id, provider_id) WHERE state = 'in_care';
CREATE UNIQUE INDEX one_chair_in_care
  ON queue_entry (tenant_id, chair_id) WHERE state = 'in_care';
CREATE UNIQUE INDEX one_live_arrival
  ON queue_entry (tenant_id, appointment_id)
  WHERE appointment_id IS NOT NULL AND state IN ('waiting','called','in_care','deferred');
CREATE UNIQUE INDEX one_billed_completion
  ON invoice_line (tenant_id, completion_id);
```

Require provider and chair in care for the dental pilot. Use a tenant-wide clinician resource ID across branches. A clinician working for unrelated tenants needs a separately authorized availability mechanism. Never expose the other clinic's calendar.

## Transaction boundaries

- Every mutation authenticates and checks scope, obtains a deduplication record, checks expected versions, writes changes, audit and outbox together, then commits before notifying. Always acquire shared locks in documented stable order. Retry serialization failures in a bounded manner under the same request key.
- Lock or conditionally update the patient safety revision and selected catalogue rows at sign. All changes to those inputs must share that locking contract. For slow external validation capture revisions first, call outside the transaction and compare again before commit. Expire incomplete authorizations.
- Lock affected invoice, payment and refund balances before applying allocations. Validate sums and currency inside the transaction. Ledger postings and receipt creation share the commit. Provider callbacks and manual reconciliation use the same posting path.
- Do not call external services under database locks. Lease outbox jobs with expiry and retries, deduplicate consumers by business key and quarantine poison jobs with an owner. A successful external effect followed by a crash requires status reconciliation before another attempt.

## Exchange boundary

Map at adapters and validate against the selected jurisdiction's implementation guide and version. Candidate [HL7 FHIR R4 resources](https://hl7.org/fhir/R4/resourcelist.html) include Organization, Location, PractitionerRole, Patient, RelatedPerson, Appointment, Encounter, AllergyIntolerance, Observation, Condition, Procedure, CarePlan, MedicationRequest, DocumentReference, Consent and Provenance. Preserve coding system, version, units, source and original IDs. Validate dental site and surface representation with the receiver. Keep dispatch order, subscription entitlements and ledger posting rules internal. This mapping alone does not confer interoperability or certification.
