# Ownership, access and the personal health record

## Who controls what

Platform → subscription account → one or more tenants → branches → departments, providers and chairs. A tenant owns its own patient IDs. Enable cross-branch sharing only where the organization has approved it. When two clinics cannot share records, give them distinct tenants even if one company pays the bill. A clinician working in both switches context explicitly. Show the selected organization and branch continuously.

| Role | Normal access | Boundaries |
|---|---|---|
| Platform operations | Provision, plans, support cases, service health, aggregate consumption, invoice subscriber | No routine patient search, impersonation, attachments or clinical exports |
| Tenant administrator | Verify staff, assign branch roles, configure letterhead, numbering, currency, prices and reminders | Clinical access requires a separate care role. Cannot grant self a prescribing credential. |
| Reception | Limited identity matching, check-in, priority request, calendar, reschedule, token and operational status | No clinical notes or prescribing. Can see an urgent handoff indicator without details. |
| Dentist / authorized clinician | Assigned charts, triage, visit, tooth chart, treatment, schedule, follow-up and signing within privileges | Server checks credentials, location, care relationship and prescribing scope |
| Clinical assistant | Assigned care tasks and attributed drafts when delegated | Cannot finalize prescriptions or sign for someone else |
| Cashier / manager | Billable items, estimates, collections and limited demographics / branch reports and refund approvals | No full chart. Large adjustments require another authorized approver. |
| Patient / representative | Explicitly linked patient and released items within current scopes | Cannot change signed history or view other patients on the phone number |
| Privacy reviewer | Access history and cases for assigned tenant | Record content requires additional case-specific authority |

A small practice may combine roles per person while retaining separate permissions and attribution. Require named accounts and a second approver for sensitive role grants. A verified sole owner needs a documented external verification path. No shared doctor login.

## Subscription lifecycle

1. Platform verifies organization, region, agreement, billing contact and initial owner. Provision an empty tenant, branch timezone, currency, approved document settings and plan limits. Setup wizard checks clinician credentials, policies, fee list, test print, contact preferences and a synthetic visit.
2. Model trial → active → past due → grace → restricted → closed. Keep provider invoice state and entitlement history separately. Proposed pricing unit is a base per branch plus active prescriber seats, optional messaging and storage allowance. No per-lookup meter.
3. Process verified payment events once by provider event ID. Reconcile late or out-of-order events with provider state. Apply a dated entitlement revision transactionally. Enforce seat limits when inviting or activating users. Never include patient identifiers in the platform billing system.
4. During grace warn owners and keep clinical operations available. Restriction after notice blocks expansion and ordinary new bookings under the approved continuity policy. Preserve access for ongoing care, essential corrections, outstanding results, records requests and exports. Provide an audited continuity route and named receiving custodian before closure. A payment failure must never delete or strand charts.
5. On offboarding provide scoped structured export, documents, file manifest, verification report and receipt of handover. End ordinary access, retain required records and holds, publish the patient access route and schedule approved disposal. Track backup expiry separately.

## Identity resolution

Name and phone are sufficient to get in line. Keep the entered display name, normalized search name, original phone and country-aware normalized contact. Allow a flagged exception for no reliable contact. A contact may belong to multiple people and a person may have several contacts. Track relationship, verification, effective dates and permission by channel. Phone changes never rewrite old records.

- Search on explicit phone completion or submit inside the authorized tenant. Show minimal masked candidates. Never broadcast whether a person attends another clinic.
- Confirm identity privately using the clinic's independent identifiers, such as patient number and stated date of birth. For a new person gather further clinical identity details before care as required. A matching phone or a code sent to it establishes neither chart ownership nor guardianship.
- If uncertain, issue a provisional registration and token. Block attaching older history, portal release and standard signing until resolved. Route urgent exceptions through the clinic's emergency identification procedure with later reconciliation. Never delay escalation for paperwork.
- A trained reviewer handles possible duplicates. Freeze conflicting writes, compare evidence, record approver and reason, preserve old IDs and provenance, reconcile clinical and financial conflicts and suspend suspect portal links. Maintain a reversible link history with a reviewed split process. Recheck releases and notify responsible staff after an error.

See [SAFER patient identification](https://www.healthit.gov/wp-content/uploads/2025/06/Safer-Guide-6.-Patient-Identification-Final.pdf) for identification risks to exercise in testing.

## Patient journey

**Enroll.** Offer a short-lived single-use invitation after identity verification. Bind it to one tenant and patient. Verify delivery channel and establish a separate authenticated account. Expire invites after use, contact change or suspected mismatch. Recovery requires renewed proof. Provide an assisted route and printed copies for non-digital users.

**Open My care.** Account selects the subject and clinic before fetching a view. An access grant says whose chart may be accessed. A release says which specific signed version is published. Check both on list, view, print, export and file fetch. Never join records across tenants by phone. An optional personal timeline can combine independently authorized items with their source labels, subject to the deployment's sharing policy.

**Publish.** After signing or financial issue, an authorized policy or reviewer creates a release with scope, audience, version and date. Show amended or discontinued status promptly even if PDF regeneration fails. Superseded items are clearly historical. Drafts, internal comments, staff tasks, suppressed records and unrelated attachments stay private. Keep a log of disclosure and correction notices.

**Contribute.** A person can maintain a private list of medicines, allergies, symptoms and uploads, choose specific entries to share and request corrections. Keep their entries in a separate personal store keyed by account and subject. Send a versioned copy to a named clinic inbox only after authorization. A clinician accepts, rejects or asks for clarification with provenance. A submitted entry never silently changes the EHR. Withdrawal stops future access where applicable and explains what the clinic already received.

**Delegate or revoke.** Verify authority and record scope (scheduling, billing, clinical), start, expiry and age-based review. Default to no family access. Recheck grants on every read. Revocation terminates sessions for that grant, invitations and queued deliveries. It cannot retrieve earlier downloads. For external sharing, require an authenticated named recipient, explicit items, expiry and access log. Offer secure patient download before introducing forwarding links.

**Act.** Confirm or request a new slot, ask for a refill or correction and track pending, accepted or declined. Route to a responsible team with escalation and confirmation. A request never reserves a slot or issues a prescription by itself. Display the clinic's urgent contact instructions outside the inbox.
