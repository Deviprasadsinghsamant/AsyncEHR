# Encounter, dental chart and prescriptions

## Chairside sequence

Open from the current token. Pin verified name, independent identifier, date of birth where available, clinician, branch and encounter. Confirm patient before recording care. Review presenting concern, medical and dental history, current medicines, allergies and reactions, relevant observations, prior treatment, images and outstanding tasks. Explicitly distinguish unknown, none reported and recorded allergies. Display who reviewed each list and when.

Capture subjective history, objective findings, assessment, plan and instructions in a short structured note with free text. Attribute contributions separately. Allow a no-prescription visit. Record consent to a procedure against the exact scope discussed, with signer, representative authority if applicable, time and documentation. Track refusals and alternatives. Quote acceptance is a separate financial decision.

## The 32-tooth chart

[Try the local selection study](tooth-chart.html) with fictional findings. It tests touch targets, numbering, history and custom comments. The production view should use a dentist-reviewed 3D model with independent tooth meshes plus a keyboard-accessible flat view. The study is schematic.

Use patient anatomical sides, as if facing the patient. Store a coding system, dentition and stable tooth code, independent of screen index. Default to permanent FDI two-digit numbers and offer Universal labels using the [ADA mapping](https://www.ada.org/-/media/project/ada-organization/ada/ada-org/files/publications/cdt/universal_tooth_designation_system_valueset_2.pdf).

```text
                     PATIENT RIGHT   |   PATIENT LEFT
Upper FDI     18 17 16 15 14 13 12 11 | 21 22 23 24 25 26 27 28
Universal      1  2  3  4  5  6  7  8 |  9 10 11 12 13 14 15 16

Lower FDI     48 47 46 45 44 43 42 41 | 31 32 33 34 35 36 37 38
Universal     32 31 30 29 28 27 26 25 | 24 23 22 21 20 19 18 17
```

- Load a licensed or commissioned compressed GLB asset on demand, keyed by content version. Each mesh maps to a site ID. Use touch picking, rotate, zoom, upper/lower isolate and reset. Keep side labels attached to anatomy. Use the same IDs for a lightweight SVG fallback, print diagram and text list. Cache geometry separately from patient state.
- Tap a tooth to see its name, number, dated history, surfaces, photos and plans. Provide whole tooth, applicable surfaces, quadrant, arch and mouth scopes. Offer mesial, distal, occlusal or incisal, buccal or labial, lingual or palatal as applicable, reviewed by a dentist. Store structured surfaces. Don't silently map an unsupported surface.
- Offer configurable findings such as caries, fracture, existing restoration, missing, unerupted and other. Require text for other. Keep patient-reported symptoms distinct. Include comment, author, effective time, encounter, status and optional image reference. Multiple observations may coexist. Unknown is the initial state. Missing positions stay selectable for history. Require review of incompatible procedures.
- Separate overlays for existing condition, proposed work, completed work and referrals. Include labels, patterns and a legend. Multi-select previews the site list before applying. Group a multi-site procedure under one billable item where appropriate. Never multiply a price just because several teeth were highlighted.
- Record changes as events. Resolve a finding with date and reference, correct a mistake by linking the superseding event. Reconstruct a past chart from its effective and recorded times. Version derived projections. Preserve issued diagrams. Add primary teeth, mixed dentition and supernumerary sites through distinct identifiers before supporting those cases.

**Example.** The dentist records a finding on FDI 16 and a separate observation on 26. Plan A has two phases. Only phase one is accepted and delivered. The chart shows completed work on 16 and a pending option on 26. Billing receives one completion ID. Subsequent visits can extend the plan without editing the old estimate.

## Add a medicine once

| Step | Behavior |
|---|---|
| Search | Search normalized brand, generic, aliases and ingredient tokens locally. Rank exact and prefix matches before other token matches. Always show strength, unit, form, route where applicable and brand together. Avoid silent fuzzy substitution, auto-selection and default doses. |
| Missing item | Allow an authorized prescriber to open **Add medicine** inline. Capture display name, ingredients and strengths with units, concentration denominator when needed, form, allowed routes, optional brand, market code and source. Exclude patient instructions and identifiers from the catalogue. |
| Confirm | Show possible duplicates without conflating distinct strengths, brands, release types or forms. Server enforces exact variant uniqueness, saves an attributed version and returns the canonical item. A duplicate race returns the existing match for confirmation. |
| Reuse | Insert the committed item into the local index immediately. Publish a scoped revision change to other devices. Personal favorites store references. A tenant may require reviewer approval for new items. In that mode, show pending and block use until approved. |
| Retire | Inactivate for future use, retain old signed text, flag affected drafts and create a clinician review task for relevant safety withdrawals. Never rewrite issued instructions. |

The catalogue is a lookup list. It does not establish that a drug is indicated, safe, licensed or available. Use a jurisdiction-appropriate reviewed knowledge source for interactions, contraindications and dosing support. [NLM RxNorm](https://www.nlm.nih.gov/research/umls/rxnorm/overview.html) is an example of normalized US drug naming. Coverage and licensing must be checked per market.

## Prepare, sign and deliver

1. **Draft.** Choose one explicit variant per line. Capture dose and unit, route, frequency or timing, duration or stop rule, quantity and dispense unit, refills if allowed, indication when required, patient-facing directions and special instructions. Support structured schedules, with reviewed text for exceptions. Keep strength separate from dose. Reuse prior lines only into a new draft with visible differences and fresh review.
2. **Review.** Show the entire prescription, allergies, current medicines, relevant patient factors, duplicates and data freshness. Check completeness, unit compatibility, contradictory schedules and duplicate ingredients. Use the approved clinical ruleset for the deployment. Show unavailable coverage prominently, including unmapped custom medicines. Block required checks when unavailable. Use the approved manual review pathway for permitted exceptions. Never present an unchecked item as safe. Record any allowed override with actor, reason and rule version.
3. **Sign.** Require an authenticated, authorized prescriber, recent verification, confirmed identity and a review tied to the exact draft, medication versions and current patient safety data. Recheck these server-side in the signing transaction. Any material change requires fresh review. Persist an immutable snapshot, issue ID, author, credential details, time, zone, template and signature evidence. If an external signature service is required, freeze the candidate and mark pending until verified, rechecking validity before issue.
4. **Render.** Use the signed snapshot for clinic letterhead, required patient and prescriber identifiers, issue date, line details and directions, signature representation, document ID and pagination. Keep each medicine and directions together. Preview long text, A4 and target local print format. A draft is watermarked. A failed render leaves one signed record with a retryable print job. Reprints use the same issued content and number.
5. **Release.** Deliver through authorized print or portal release. Track receipt where required. External pharmacy transmission needs an approved connector, message status, reconciliation and cancellation path. A generated PDF alone is insufficient for that workflow.
6. **Correct.** Allow cancellation with reason, or replace by signing a linked new prescription. Preserve the prior version, mark its status everywhere, notify recipients and track acknowledgement where needed. Do not assume a downloaded or dispensed copy can be recalled.

Use the [SAFER order entry guide](https://www.healthit.gov/wp-content/uploads/2025/06/SAFER-Guide-3.-CPOE-Final.pdf) to plan clinical review and alert testing. No clinical rules or real medication regimens are supplied here.

## Prescription print specification

Use an approved template per issuing jurisdiction, language and paper size. The following layout is for prototype review with a prescriber. Brackets identify fields and must never appear as empty placeholders on final output.

```text
                 DRAFT • NOT VALID FOR DISPENSING
[Clinic legal name]                          [Branch and contact]
[Prescriber name and qualification]          [Registration authority and ID]

[Patient full name]                          [Required verified identifiers]
[Issue date and local time]                  [Prescription ID and version]
----------------------------------------------------------------------
1   [Full medicine name] • [Strength and units] • [Form]
    [Dose and unit]   [Route]   [Timing]   [Duration or stop condition]
    [Full directions in the patient's language]
    [Quantity and unit]                      [Refill instructions]

2   [Repeat complete line group as needed]
----------------------------------------------------------------------
[Patient-specific precautions and instructions approved by prescriber]
[Follow-up if applicable]                    [Clinic contact]

[Required signature block]                   [Issue status]
[Patient identifier]     [Prescription ID]   [Page number of total]
```

Repeat the identity strip on every page. Use embedded fonts for supported scripts, high contrast and explicit units. If a line group cannot fit, move it to the next page or require a reviewed continuation format. Prevent silent truncation and blank signed pages. Derive preview and issue from the same structured fields. Any material content change invalidates the review. Keep the draft watermark until all required signing steps have succeeded. Include no invoice balance or unrelated history.
