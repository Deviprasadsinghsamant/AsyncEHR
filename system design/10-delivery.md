# Delivery plan and acceptance tests

The one-chair React and FastAPI pilot now has an [implementation guide](../README.md) and [operator checklist](../OPERATIONS.md). The wider multi-clinic scenarios below remain acceptance targets.

## Decisions before a real pilot

| Owner | Decision and proposed starting point | What it changes |
|---|---|---|
| Founder and local advisors | Select country, data region, contracts, record custody, clinician qualifications and permitted prescription delivery | Tenant boundaries, identity fields, required documents, signature, retention and external integrations |
| Dental lead | Validate permanent tooth map, surfaces, findings, mixed-dentition exclusions, urgent escalation and credential rules | Clinic eligibility, chart assets and signing safeguards |
| Prescribing lead | Approve medicine data, custom entry review, safety checks, permitted manual exceptions and downtime process | Which items may be signed and which workflows remain disabled |
| Clinic manager | Agree chair availability, booking grace, priority ownership, coverage and the definition of daily earnings | Dispatch, reminders, operational reports and staffing |
| Finance lead | Choose currency, prices, rounding, taxes, local numbering, payment channels and refund approvals | Quote, invoice, receipt and reconciliation behavior |
| Privacy lead | Approve patient verification, proxy age rules, access/release, withdrawal, messaging and export policy | Portal grant and retention rules |
| Engineering | Measure device fleet, network, local cache restrictions, catalogue size, simultaneous users, peak writes, image volume, hosting budget and outage tolerance | Performance baselines, redundancy and capacity |

## Delivery sequence

1. **Prototype with synthetic people.** Test [tooth interaction](tooth-chart.html), paper queue ordering, prescription review and two sample print formats with reception, a dentist, cashier and patient. Record mistakes, taps and completion times.
2. **Organization and arrival.** Implement tenant setup and access controls, audit, isolated test tenants, subscription lifecycle, schedule and resources, provisional identity, queue and stream replay. Demonstrate concurrent staff actions.
3. **Clinical visit.** Add medical history, safety review, notes, attachments, odontogram, consent, procedures, versioned catalogue, local lookup, prescription signing and correction. Require clinical and print review.
4. **Checkout and continuity.** Implement plan alternatives, quotes, actual completions, receipts, reconciliation, reminders and patient releases. Complete optional patient enrollment, personal entries, correction requests and restricted representative access.
5. **Pilot gate.** Run the tests below, a downtime shift, restore, clinical safety review, local compliance assessment, independent access review and finance reconciliation. Resolve critical issues before real data. Start with one branch with a named fallback lead. Verify isolation again before the second subscriber.
6. **Expand from evidence.** Review weekly adoption, queue waits by tier, unresolved chart tasks, wrong-patient near misses, overrides, print failures, reminder delivery, rebooks and cost per completed visit. Use these to prioritize the [next capabilities](01-product.md).

For existing clinics, inventory source systems and rights. Map local IDs, timezones, code systems, consent history and opening balances. Stage an encrypted import with source keys, dry-run counts, attachment checks and exception reports. Do not merge by phone. Get clinical and finance sign-off, freeze or reconcile deltas, preserve source read access and rehearse rollback. Never regenerate old prescriptions as new orders.

## Acceptance suite

Use synthetic patients, two unrelated tenants with overlapping local IDs, shared contact numbers, two branches, two doctors, three chairs, a revoked representative, two different price lists and a slow tablet.

| ID | Exercise | Pass condition |
|---|---|---|
| A01 | New walk-in using just name and phone, repeated submit and timeout | One token. No booking required. Ambiguous matches never reveal history. |
| A02 | Family shares phone, number reused, contact corrected, accidental duplicate split | Independent charts, no inherited grant, reversible audit and old deliveries stopped |
| A03 | Staff and doctor move same slot, including overlap, DST and cancellation | One valid version. Loser gets conflict. No stranded reservation or obsolete pending reminder. |
| A04 | Two simultaneous calls for one waiting token and two starts on one chair | Single winner. Board, active clinician, deferred count, reassignments and strike-through agree across clients. |
| A05 | Urgent flag, routine burst, long wait and shift handoff | Acknowledgement and escalation visible. Policy order deterministic. No silent loss at midnight. |
| A06 | Select all 32 sites in both numbering modes, missing tooth, multi-surface, custom note, amendment | All IDs round-trip, side labels correct, historical chart reproducible and one fee per intended unit |
| A07 | Add same medicine concurrently, add second strength, retire selected item during drafting | One canonical exact variant. Distinct strengths. Stale sign blocked. Prior issue unchanged. |
| A08 | Duplicate sign, changed allergies, revoked prescriber, unavailable required check and failed PDF job | One issue for valid input, all invalid cases blocked, renderer retry uses same number |
| A09 | Partially accept estimate, price change, partial capture, repeated callback, failed refund and credit | Reproduce [worked totals](05-billing.md). No double posting or receipt for a pending charge. |
| A10 | Grant scheduling only, try document access, revoke during active session | Unauthorized details withheld on every channel including downloads, caches and live streams |
| A11 | Simulate tenant switch, stale browser tab, export, worker retry, expired support access and unpaid subscription | No cross-tenant data. Continuity access and offboarding remain auditable. |
| A12 | Kill stream, replay duplicated and out-of-order events, restore after cursor expiry | Recovered board equals authoritative state. No missing transitions or duplicated side effects. |
| A13 | Worker timeout during send, stale appointment, quiet hours and opt-out | Correct recipient and revision, no blind retry, visible failure and manual follow-up |
| A14 | Restore database and files with already captured payment and previously revoked release | No second capture or re-exposure. Validate measured recovery time and recoverable point. |
| A15 | Keyboard, touch, color-blind labels, long names, long directions, multipage print | Selection and status work without color. No clipped medicine names, units or signature details. |

## Cost and performance experiment

1. Seed 10,000 fictional variants with aliases, similar names and duplicate prefixes. Record cold session, unchanged warm session, one changed row, expired delta, storage denied and role change.
2. Capture network traces and browser input timings on target devices. Enter 1,000 characters including backspace, paste, typo and no results. Assert zero autocomplete traffic, including analytics. Count background manifest, saves and stream events separately. Verify one initial snapshot per scope and no unchanged repeat body.
3. Replay identical synthetic visits against a test-only per-key search baseline and the local index. Warm up, then hold the [modeled peak](06-architecture.md) for 30 minutes. Include a hot branch, reconnect storm, simultaneous exports and slow printer. Repeat three times with the same resource limits.
4. Compare completed visits per minute, p95 and p99 user latency, API count, egress, memory, DB and worker utilization, cost estimate, errors and reconciliation results. Include abandoned and failed attempts. Record hardware, network, dataset, code revision and test date.
5. Reject any isolation or clinical integrity failure, missing accepted write, duplicate posting, regression in sustained completed throughput or missed agreed usability target. Diagnose the bottleneck and rerun before claiming improvement.

These are proposed tests. No production stack has been implemented or load-tested.
