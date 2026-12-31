# Phase 13 · Partner pilot review

Open **Administration → Pilot review** on the service with the organisation console enabled. Clinic or patient sessions cannot access the owner operations. The three views cover activity, a two-partner comparison and a synthetic lab exchange. Nothing here changes the feature package, collects payment, sends data to a partner or publishes a study automatically.

## Collect a review

1. Select the partner and facility. Choose a period up to 31 days ending today or earlier in India Standard Time. Use the agreed clinic calendar, switch off closure dates and confirm any weekend working days. Start with the same period for both partners.
2. Choose **Fetch activity**. A scheduled day is active when an outpatient visit is completed. Completed visits use the closing date. Visits on unscheduled days count towards cost per visit and are excluded from the active-day numerator. Cases marked left are separate. The first completion is scoped to the date range. Choose the launch date as the start to measure initial adoption.
3. Review the daily strip, weekly unique contributors to closed visits and the median and nearest-rank P90 arrival-to-start times for completed visits with both timestamps. Counts reflect recorded workflow roles, not all signed-in staff. Legacy visits without a facility are attributed to the primary site. Historical data may lack role or delivery counters. Partial weeks are grouped by Monday.
4. Reconcile facility charge flags and unreviewed pages in Finance. Open shifts, variances and messaging are clinic-wide signals. Avoid adding them across facilities of the same tenant. A push acceptance is a provider response. A failed delivery is an expired endpoint or terminal retry failure. A retry may later succeed. Use the staff worklist for investigation.
5. Enter the proposed fee, staff seats, optional usage allowances and actual usage for the selected period. Use the same reporting period for the shared project and both allocations. Record measured reads, writes, cloud cost, AI spend, support time and cost, other costs, near misses and outstanding incidents from the pilot logs. Use estimates if these have not been measured. The app has no cloud billing account credentials and does not infer spend from sample traffic.
6. Enter the partner's decision and a non-identifying evidence reference. Keep contracts, clinical details, incident narratives and consent documents outside product analytics. Review and save. The server rechecks the selected period before saving and rejects stale activity. An identical retry reuses the same snapshot. Changed inputs create a new snapshot.

Costs and fees are integer paise on the server. The facility cost is allocated cloud plus AI, support and other costs. Cost per completed visit is unavailable if no visits completed. The proposed margin equals fee less total costs. Excess usage prompts a pricing review without charging for excess usage or restricting care.

## Compare and share

Choose **Compare → Load saved reviews**. The list shows the latest 30 saved reviews. Select the same dates for two independent partners. Review each adoption denominator, the paid continuation and renewal counts, unreviewed service charges, open variances, unresolved incidents, allowances, cost basis, total margin and allocation consistency. A paid agreement or renewal counts as continuation. Interest alone does not.

The roadmap calls for more than half of scheduled days active at both partners and a paid continuation from at least one. Review actual costs, reconcile incidents and verify partner acceptance separately. A clean comparison is an input to a human rollout decision. Only the supplied evidence can establish retention, willingness to pay or production economics.

Case studies are private until an owner records separate, partner-specific approval references for the exact pair and explicitly chooses **Publish by link**. Download and check the Markdown draft first. The link is readable by anyone who has it on a publicly accessible deployment. It contains dates, site-level aggregate counts, definitions and a paid continuation ratio. Small groups may still be identifiable from context. Recheck approval for those exact figures. Use **Manage published links** to reopen an older publication, then withdraw sharing permission to invalidate the URL and disable exports. Already downloaded copies require separate handling. No production study has been created as part of this implementation.

## Partner laboratory rehearsal

Use **Lab rehearsal → Load run**. Enter a partner code and prepare one synthetic order. Simulate an outage and retry the queued order. Retrying retains the same order ID. Download the JSON order and sample replies. Exchange them only through the agreed sandbox channel. The partner can return individual JSON files using the same contract. There is no production connector, automatic partner transmission or chart import.

The fixed `pilot-lab.v1` exercise uses a fictional subject and test. Load each sample, then choose **Check response**. Verify a wrong subject or order is rejected, an acknowledgement is accepted, the original result is staged once, a duplicate produces no new result and a revision referencing the original is staged. Invalid schemas, partner mismatches, conflicting content and out-of-order messages cannot advance the run. Review both values and reconcile all six checks. Enter an acceptance reference only after external confirmation. Otherwise close as a local rehearsal. Retain the receipt and repeat with the partner before claiming interoperability. An abandoned run keeps its event history.

## Operating footprint

Reports are user-initiated. A fetch reads one day and one financial summary per date, monthly delivery counters and fixed authentication and directory documents. Saving revalidates the source period. The React view keeps up to five activity results in memory for the selected facility. Switching clinics or facilities clears that cache. Comparing two saved reviews uses their snapshots. The lab uses a bounded active state and append-only event receipts. Public links read one projection, without reading charts. Delivery settlement adds one monthly counter read and write per nonempty settled batch. Staff participation reuses lane and daily records. There are no new pollers or workers. Monitor reads, writes, document size, retries, Cloud Run and optional service costs. No free-tier guarantee is implied.

Critical checks use `python -m unittest tests.test_partner_review`, `python -m tests.emulator_tests --pilot` and, after a production build, `node frontend/tests/workflow-layout.mjs --pilot`. Use only disposable fictional fixtures for these checks.
