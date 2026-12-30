# Feature controls for clinics and hospitals

**Implementation guide · version 1**

The [owner workflow](../ORGANISATION.md#feature-access) is implemented in `frontend/src/admin/features` and `backend/features`. A deployment alone does not change existing package selections. The registry in `policy.py` defines the exact package contents. The examples below illustrate how to offer the packages. Pricing and pilot acceptance remain business decisions.

### Release boundaries

- The initial packages include core clinical records and financial workflows. Dental charting follows the clinical template. Treatment plan templates have a separate entitlement. Shared patient records, corrections, authentication and safety checks remain core.
- A change can take effect now or replace a single scheduled revision. Past revisions and proposals remain in the audit trail. The server resolves expiry at request time. Unmanaged installations use a pinned compatibility package. Previewing it provides a read-only comparison before applying the first snapshot.
- The pause option stops new intake and optional starts after two distinct owners approve. There is no destructive hard shutdown in the product editor. Unknown impact totals require manual reconciliation. They never authorise stopping existing work. Emergency service shutdown and session revocation remain operational procedures.
- Commercial access and staff authorisation are separate. A role preview never reveals actual patient assignments. Operators must still verify rollout eligibility, notifications, backup recovery and service readiness before site activation.
- The deployment setting `DISABLED_FEATURES` accepts comma-separated registry keys as a platform stop on optional starts. Apply to all relevant services. Use service-specific incident response to revoke credentials or block traffic when needed.


An organisation owner should be able to answer three questions from the clinic screen. What did this customer buy? What can their team use today? What happens to patients already in care if we change it?

## Packages and customer boundaries

Use the existing organisation admin at `/admin`. Select a clinic, then open **Features** next to subscription and team management. One tenant is one record boundary. A hospital with three departments can run shared records in one tenant. Independent customers must remain in separate tenants even if they share a management company or a phone number.

Offer a few versioned templates and explicit add-ons. Avoid a switch for every button. The examples below are product suggestions, with pricing left open.

| Package | Included by default | Possible additions |
| --- | --- | --- |
| Clinic | Patient chart, booking, queue, consultation, prescriptions, patient access, payments and pending actions | Dental chart and plans, public queue board, dictation |
| Multispecialty | Clinic plus parallel consulting rooms, referrals, nursing intake and diagnostics workflows | Imaging operations, additional locations, advanced analytics |
| Hospital | Multispecialty plus admission and discharge workflows at approved sites | Pharmacy, theatre, critical care and other individually cleared services |

Treat diagnostics ordering, in-house fulfilment and patient release as distinct permissions. A small clinic may order an external test without operating a lab. A hospital may own an imaging service but run it only at the main site. A pilot contract never activates an unapproved hospital workflow.

### Owner experience

1. **Overview** shows tenant name, stable code, subscription state, end date, plan version, affected facilities and last change. Search or filter by enabled, blocked, expiring or overridden.
2. **Feature table** groups rows by care, operations, patient access, automation and reporting. Show the plan default, override (inherit, allow, deny), effective status, reason and optional end date. For example, *Imaging · Included · Off at North branch · No staffed imaging room*. A branch may narrow access only.
3. **Impact preview** shows the exact before and after values, missing dependencies and counts of open work by type. Preview as a role at a facility using policy decisions only. Never impersonate staff or expose patient names to the organisation owner. Count from existing bounded projections on demand. An incomplete count is labelled unknown and blocks unsafe cutovers.
4. **Apply** requires a change reference, reason and effective period. Verify the target clinic and require fresh owner authentication for high-impact changes. Require a second authorised reviewer for a hard shutdown with active care. Log both identities. No bulk edit by default.
5. **History** shows who changed what and when, expiry and affected sites. Roll back by previewing and applying a new revision. Recheck current prerequisites. Never rewind records or erase the audit trail.
6. Facility managers see purchased capabilities and setup steps for their sites. Only the organisation owner can expand a contract. Staff see enabled tools, plus a clearly labelled completion route for existing work. Patients see appropriate actions without commercial or upgrade messages.

## Policy model

Keep billing lifecycle, product entitlements, operational readiness and staff permissions separate. Today `backend/admin/subscription.py` computes lifecycle from the live subscription, `backend/admin/organisation.py` handles owner changes and `backend/auth/permissions.py` handles staff access. Directory activation, clinical templates, ward rollout and partner gates already have their own checks. Preserve them.

| Layer | Decision and authority |
| --- | --- |
| Deployment safety | Platform emergency stop, supported environment and pilot gates. A clinic cannot override these. |
| Subscription | Existing trial, active, past due, grace, restricted and closed states, including existing care exceptions. |
| Entitlement | Versioned base package plus valid tenant overrides. Unknown keys fail closed. Expired overrides revert to the pinned plan. |
| Facility | Site exclusion, staffing, configuration, active duties, available beds and published templates. |
| User and patient | Role, facility grant, active care relationship, document visibility, patient consent and proxy scope. |
| Operation | Read, start new work, continue a linked episode, release, administer, export or dispatch an external request. Recheck the actual resource and state. |

Every applicable layer must permit the operation. A paid module never grants access to a chart. A shared chart must never bypass an author restriction. Separate the ability to view signed history from the ability to start a new service. A disabled AI feature must stop sending audio and chart context even during an open visit.

### Registry and persistence

- Define a code-owned registry of stable keys such as `opd.parallel`, `intake.vitals`, `diagnostics.order`, `diagnostics.lab`, `diagnostics.imaging`, `ward.admit`, `pharmacy.dispense`, `patient.booking`, `patient.upload_requested`, `queue.display` and `ai.dictation`. Include dependencies, conflicts, scope, supported operations, readiness check, retirement policy and UI label. Validate cycles and orphan routes in CI.
- Pin each customer to a package revision. Publish new versions for new contracts. Preview migrations for existing customers, with no silent expansion on a release. Keep limits such as licensed facilities, active doctors and monthly AI usage separate from boolean flags.
- Store a compact entitlement snapshot alongside already-read tenant configuration, with a separate revision from billing. Update both subscription writers to preserve it. Keep the plan definitions in versioned application code, and read the live revision inside protected transactions. Avoid one document per toggle, listeners and per-user fan-out. For many facilities split only the affected site's exclusions into its existing configuration.
- Example for a fictional customer, with an exclusive UTC expiry and a branch exclusion

```json
{
  "revision": 12,
  "plan": "multispecialty@2",
  "overrides": {
    "ai.dictation": {"mode": "allow", "until": "2027-03-31T18:30:00Z"},
    "queue.display": {"mode": "deny"}
  },
  "facilities": {"north": {"deny": ["diagnostics.imaging"]}}
}
```

Resolve times on the server. Display dates in the clinic timezone. Check expiry on every relevant request, including background dispatch, so enforcement needs no nightly scan. Keep future scheduled revisions immutable and apply only one effective revision at an instant. A missing or corrupt policy on a migrated tenant denies new optional features and alerts support. Preserve authorised safe reads and completion paths.

## Safe changes

| Situation | Behaviour |
| --- | --- |
| Downgrade while a patient is admitted | Stop new admissions. Keep existing treatment, medication administration, transfers, billing and discharge available to authorised staff until reconciled. |
| Lab removed with pending results | Stop new in-house orders. Preserve collection for existing commitments where safe, verification, urgent contact, handover, acknowledgement, corrections, release and follow-up. Keep pending actions visible. |
| Patient booking switched off | Hide new self-booking. Keep existing appointment details and cancellation or staff assistance. |
| Doctor limit reduced | Prevent new seats above the limit. Require named cover before deactivation. Never automatically lock a treating doctor out mid-visit. |
| AI, messaging or uploads disabled | Stop new external sends or uploads. Cancel unsent jobs, provide manual fallback and preserve signed documents. Continue urgent clinical escalation through the staffed workflow. |
| Security incident | Immediately revoke affected sessions, devices and downstream jobs as appropriate. Use a documented downtime and reconciliation process. Commercial grace cannot override an emergency stop. |

Completion must be linked to a real pre-change order, visit or admission and an allowed transition. Do not accept a client-supplied “existing patient” boolean. Never make audit logs, account protection, backup, record integrity, clinical warnings, consent or access to already-released records paid extras.

## API and rollout

1. **Inventory and shadow evaluation.** Map each API, staff route, portal route, dashboard source, export, display and job to a registry operation. Create an explicit legacy snapshot matching each tenant's existing permissions. Compare old and proposed decisions without changing behaviour. Flag unknown configurations for review.
2. **Read-only preview.** Add owner-only policy read and preview endpoints using the existing tenant resolver. Return a redacted capability map and revision in each workspace bootstrap. On mobile use stacked feature rows with a sticky review button. Clear stale workspace data on a revision change or denial.
3. **Enforce one reversible feature.** Start with queue display pairing and rendering. Test revocation on an already paired device. Then introduce patient self-booking and AI. Enforce in FastAPI on direct URLs, commands, idempotency replays, file reads and workers. Recheck immediately before external dispatch. Never rely on hidden React links.
4. **Audited changes.** Use expected revision and idempotency key. Validate plan, dependencies, tenant, site and reason, then atomically write the snapshot, immutable before/after event and receipt. A stale editor receives a conflict and fresh preview. Log identifiers and reason codes without patient data. A change never bills a card.
5. **Clinical modules last.** Rehearse downgrade and rollback with active cases, missing personnel, outages and delayed lab results. Only enable contracts after site sign-off and a reconciliation drill.

Measure reads per workspace open, writes per upgrade and rejected requests by module. Count usage at the operation boundary with idempotent reservations for metered external calls. Avoid per-click counters. Display estimates and alerts separately from hard usage limits.

**Acceptance criteria** include tenant isolation, branch narrowing, expired trials, no privilege escalation by override, dependency failures, two owners editing concurrently, stale tabs, revoked staff, restricted documents, repeated commands, pending clinical work after downgrade and rollback without data loss.

**Commercial decisions before wider rollout** are the initial package contents, which add-ons are metered, who can approve sensitive changes and whether a hospital group needs independent tenant contracts per legal entity. Start with a single tenant per record boundary and opt-in additions. Cross-tenant sharing requires a separate design.
