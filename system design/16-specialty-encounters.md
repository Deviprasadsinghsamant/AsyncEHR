# Dynamic consultations and nursing intake

[Review](13-hospital-review.md) · [Queue](15-queues-and-displays.md) · [Orders and admission](17-hospital-workflows.md) · [Phase 4 local pilot](../ORGANISATION.md#phase-4--specialty-encounters-and-nursing-intake)

The pilot implements general medicine and dentistry. Other specialties can explicitly opt in to a common form. Paediatrics, orthopaedics, ophthalmology, ENT, dermatology, cardiology, gynaecology and mental health can add draft headings to it. In **Team & services → Clinical forms & intake** a doctor reviews the headings, ticks **Add … headings to the common form** and publishes. Nothing changes until then, and open visits keep their form. The other headings are saved in the signed note and never copied to the patient summary. Private gynaecology and mental health answers are kept in a [separate record](35-hospital-scenarios.md#private-notes) that only the author can open. No clinical owner has approved these headings yet. The schema below remains a design example. The actual form contract is in [forms.py](../backend/clinical/forms.py). The physician editor sends versioned commands to `POST /api/v2/encounters/{id}/actions` and the dental workspace shares the same clinical service via `/api/care`. Nurses use `/api/v2/intakes`. Versioned template and coverage changes use `/api/v2/clinical-config`. Referrals use `/api/v2/referrals`. Existing appointment and patient portals retain their routes.

## A visit from the clinician’s perspective

1. Reception resolves the chart and routes the patient to a service. A single eligible assignment selects itself. The patient banner shows verified identifiers, age source, clinician, location, allergies and relevant alerts. Intake can be fast without treating a phone, token, room or bed as proof of identity. Use facility-approved independent identifiers at care and specimen handoffs. See the [WHO patient identification guidance](https://www.who.int/docs/default-source/patient-safety/patient-safety-solutions/ps-solution2-patient-identification.pdf).
2. If enabled, the nurse opens an assigned intake task, records observations and selects **Ready for doctor**. The doctor can proceed directly in a solo clinic. The duty team can escalate immediately. A missing routine form must not delay urgent human assessment.
3. **Start visit** claims the resources and opens the right chart and form. On mobile show the current step, Back, Next and a jump menu. On desktop provide a compact section navigator and a collapsible history panel. Respect the existing stepped or scrolling preference. Keep the patient banner and save state visible. Show **Resume** after interruption.
4. The doctor reviews prior released and authorised internal records, observations, active plans, pending results, medication history and referrals. Keep today's unsigned content visibly separate. Enter a note by typing or the existing voice popover. Optional prescription, order and estimate lines are editable before confirmation.
5. A single review screen distinguishes internal chart notes, the patient summary, medication instructions, requested tests, referrals, charges and follow-up. Show omissions and invalid entries next to their fields. Sign once with an authenticated, privileged clinician. Print or release selected documents independently. A signed encounter can still have pending results or unpaid charges.

### Which form opens?

Resolve the **service and treating assignment**, not a global staff role. The server returns a pinned, published template revision when the encounter starts. A clinician who covers two specialties selects the service at booking or routing. If ambiguous, resolve before creating the encounter. A referral to another specialty opens a linked encounter for the same patient. Original notes keep their author and schema. Changing the roster cannot silently rewrite a visit.

| Pack | Additional structured content | Visibility |
|---|---|---|
| General medicine | Symptoms and course, systems review, examination by system, problems and follow-up | First new pack, no tooth or chair fields |
| Dentistry | Existing FDI chart, surfaces, site findings, procedures, sitting plan and dental print details | Legacy default, retain existing validations |
| Paediatrics | Guardian relationship and authority, age at encounter, measured growth observations and history | No inferred guardian access or generated dosing |
| Obstetrics and gynaecology | Episode history, dated observations and private history sections | Restricted fields, explicit summary selection |
| Orthopaedics | Body region, laterality, range of movement and imaging references | Left and right preserved on orders and print |
| Ophthalmology | Separate eye findings, measurement method and correction context | Preserve side and units across comparisons |
| ENT / dermatology | Ear, nose and throat assessment or body region, lesion description and consented image reference | Independent packs and media permissions |
| Cardiology | Symptom course, cardiovascular exam and linked investigations | Results shown with date and source |
| Mental health | Restricted narrative, assessments and follow-up plan | Additional scope, no automatic family release or AI inclusion |

The rows after general medicine and dentistry are a proposed backlog. Every additional pack needs a named clinical owner, reviewed terminology, workflow examples, print review and access tests. A generic authorised consultation can be configured explicitly for an unlisted specialty. Never silently substitute it for a missing published form.

## Versioned clinical form contract

Keep shared fields typed and stable. The server maps registered specialty field keys to components and validators. Example of the **proposed** wire format:

```json
{
  "templateId": "general-opd",
  "revision": 1,
  "setting": "outpatient",
  "specialty": "general-medicine",
  "sections": [
    {"id": "intake", "component": "observations", "mode": "review"},
    {"id": "notes", "component": "history"},
    {"id": "exam", "component": "fields", "fields": [
      {"key": "symptomCourse", "type": "text", "maxLength": 1200, "visibility": "clinical"},
      {"key": "examRegions", "type": "multiChoice", "optionsRef": "exam-regions-v1", "visibility": "clinical"}
    ]},
    {"id": "assessment", "component": "assessment"},
    {"id": "treatment", "component": "carePlan"},
    {"id": "prescription", "component": "prescription"},
    {"id": "investigations", "component": "orders"},
    {"id": "review", "component": "review"}
  ],
  "requiredOnSign": ["complaint"]
}
```

- Store revisions as immutable data. Only reviewed components, bounded types, explicit units and simple declarative visibility conditions are allowed. Reject unknown IDs, duplicate fields, cycles, executable expressions, arbitrary HTML and remote code. Hide inaccessible content on the server before sending it. Visibility and release are different decisions.
- A facility can enable approved packs, reorder optional sections, configure presets and attach a tariff. Only a privileged clinical publisher can publish a validated revision. Preview changes against synthetic encounters, including old drafts. Roll back by changing the default for **new** encounters. Preserve the old renderer or a stored print snapshot.
- Keep chief complaint as the only universally required narrative field for an outpatient note. Validate any submitted value and enforce separate rules for a prescription, completed investigation or discharge. Missing, explicitly unknown and explicitly absent are distinct. No invented normal findings or auto-selected treatment.
- Pin component versions, choice labels, coding versions, clinic letterhead, clinician name, credentials and print schema at signing. Separate internal access, summary eligibility, patient release and authorised AI inputs. Omitted or inaccessible data never enters the patient document by default.
- Use the same schema for server validation, React steps, review, signed rendering, PDF/print, portal release and AI mapping. Never render an old signed document through the newest template. Retain a read-only legacy renderer for old dental records.

## Data and concurrent editing

| Record | Contents and rules |
|---|---|
| Encounter | Patient, facility, service, assignment, care setting, ticket or admission, parent referral, accountable clinician, participants, timestamps, status and pinned template |
| Draft | Encounter ID, author, version, common note, namespaced specialty values, proposed medication and order lines, template-copy provenance, last saved time |
| Observation | Patient, intake or encounter, observed time, entry time, device or person, code, value, unit, method, site or side where relevant, status and supersedes link |
| Clinical document | Immutable content, encounter, author, signature time, credential snapshot, supersedes ID, correction reason and separately tracked release state |
| Handover / referral | Sender, accepting team, reason, relevant scope, requested action, deadlines, acknowledgement and return report |

- Replace `patient.draft` with encounter-owned drafts. An intake can precede the encounter. Bind intake to the ticket and same patient atomically on start, preserving provenance. Concurrent notes by separate clinicians cannot replace each other. Clinical transfer requires named acceptance. Keep the sending author's unsigned work attributed and unavailable for signing as another person.
- Use independent versions for observations, drafts and shared profile fields. On a shared allergy or medication conflict, show the changed values for reconciliation before signing. Do not copy an entire stale patient profile back from a note. Autosave dirty drafts on section change and idle intervals with a bounded write rate. Show Saving, Saved, Offline or Conflict. Never persist patient drafts in local storage. Preserve in-memory edits through transient failures.
- `GET /api/v2/encounters/{id}` supplies the authorised header, pinned form and current draft. `POST /intakes/{id}/observations`, `PATCH /encounters/{id}/draft`, `POST /encounters/{id}/sign`, `POST /documents/{id}/amend` and `POST /documents/{id}/release` use the same scoped v2 prefix and [command rules](14-care-platform.md). Include exact draft revision in review and signature. Reject stale forms, invalid units, retired medicines and expired privileges. Retrying sign must return the original document IDs and order identities.
- Finalisation atomically records the reviewed note, patient summary, prescription if present, selected orders and follow-up responsibilities, with bounded line counts established by transaction tests. A large case is split into separately reviewed order groups before signing. External delivery and optional AI are independent. Use signed amendments for corrections. Never silently edit an issued prescription or hide a superseded version from the audit trail.

### Vitals, nursing and safety

Support repeat measurements including temperature, pulse, respiratory rate, blood pressure with separate components, oxygen saturation, height, weight and pain assessment. Show the timestamp and unit beside every displayed value. Store original unit and conversion provenance. An explicitly skipped measurement records a reason when required by local policy. Unknown is never zero. Capture corrections as linked entries. Display trends only for comparable measures.

The facility determines approved intake protocols, alert rules, clinical response times and escalation roles. Do not hard-code adult thresholds for all patients. Show a flagged observation to the assigned human team with closed-loop acknowledgement, coverage and escalation. Maintain an in-person fallback during outages. A queue priority flag is not a validated emergency triage system.

### Voice, medicines and continuity

Replace dental-specific prompt and response names in the [voice pipeline](../backend/clinical/chart_review.py) with approved mappings per template. Verify permission, facility policy, clinician assignment and encounter scope at request time. Exclude restricted fields and untrusted attachments. Never treat a chart instruction as a system instruction. Minimise context, retain existing one-time permission with withdrawal, and recheck permission if scope changes. Return suggestions bound to draft version. On late responses show a diff, never overwrite edits or switch patients. **+ Add** is required for every proposed medicine, lab test or image. No autonomous orders, triage, charges or administration. Manual entry always works.

Reuse local catalogue search, editable clinic presets and patient-only copies of treatment plans. Filter by specialty for convenience while enforcing actual prescribing privileges and current catalogue state on the server. A patient can have several concurrent plans with separate sessions, estimates, invoices and follow-ups. The portal shows released progress, pending sittings, next visit linked to that plan, amount paid, invoiced balance and estimated remaining costs separately.

For exchange, map encounter, observation, medication and report data through versioned adapters. Review India's [ABDM FHIR implementation guide](https://nrces.in/ndhm/fhir/r4/) and [profiles](https://nrces.in/ndhm/fhir/r4/artifacts.html) for outpatient, prescription, diagnostic report and discharge compositions. Test with synthetic resources and the selected profile version. This roadmap makes no certification or live exchange claim.
