# Running the clinic day

## What Today shows

Example at 10:10, one branch, two dentists. Reception sees names privately. The waiting-room display sees only called tokens and destination.

| Token | Arrival | Assigned | State | Next action |
|---|---|---|---|---|
| A17 | 09:48 | Dr A | In chair 1 since 10:01 | Finish exam |
| B04 | 09:54 | Dr B | Called | Start, recall or defer |
| A19 | 10:06 | Dr A | Waiting • clinician priority | Next eligible for A |
| A18 | 10:03 | Dr A | Waiting • routine | Review if wait threshold crossed |
| ~~A16~~ | 09:22 | Dr A | Completed 09:57 | Checkout pending |

**3 remaining to start**, **1 in care**, **1 complete**, **1 checkout pending**. Scheduled people who have yet to arrive and deferred patients have separate counters. Show cancelled and left-before-seen in history. Never strike through an active patient. Use a completion label and timestamp alongside strike-through so screen readers and printed lists agree.

## Book, change and arrive

- Calendar by clinician and chair. Use branch wall time for display with timezone, working hours, holidays, buffers and duration. Store UTC instants plus scheduling zone. Reject nonexistent daylight-saving times, ask which offset for ambiguous times. Check both clinician and resource overlaps including buffers.
- Reception and authorized doctors can create, move, reassign or cancel. A move submits the existing version, new interval, resources and reason. In one transaction replace reservations, append history, increment schedule revision, retire old reminder intents and enqueue new ones. On conflict the original slot remains intact. Show alternatives and require a fresh choice. A checked-in appointment needs explicit queue disposition before moving. Preserve an active visit and book a new follow-up separately.
- Appointment states are scheduled → confirmed (optional) → arrived → fulfilled, with cancelled and no-show exits before arrival. A move preserves ID and history, resets confirmation when necessary. Mark no-show after the clinic's grace period with staff review. A cancelled slot can go to the waitlist.
- Clicking **Arrive** on a booking or **Add walk-in** produces a queue entry. Walk-ins do not require dummy calendar slots. Offer to match today's booking before creating another entry. Allocate a unique, stable branch/day token on the server. Keep it through reassignment and across midnight for active visits. Use a new token for a genuine return visit. Suppress double taps and replayed requests.

An arrived patient who leaves before care gets a **left without visit** disposition on the booking and queue entry. If the patient instead requests another day, close the old entry as rescheduled and move the same booking back to scheduled in one transaction. Preserve the original arrival event. Never mark either case as a no-show.

## Who is next

Maintain a shared unassigned pool and clinician lanes. Show predicted next per lane, with final assignment on claim. Never double-count a pool patient on the branch dashboard.

1. A staff concern immediately alerts the designated clinician and starts an acknowledgement timer. The clinic's emergency procedure takes precedence over waiting for the software. A clinician records urgency, reviewer, reason and review time. Keep clinical severity distinct from an operational accommodation. No automated diagnosis.
2. Eligible entries are arrived, waiting, within resource and clinician scope, ready and unclaimed. Exclude deferred entries until explicitly returned. Sort first by clinician urgency, then due booked patients within the clinic's protected window, then eligible arrival time and stable sequence. Default to FIFO within the same tier. Early bookings join the due tier at their slot. Late arrivals outside grace return to ordinary arrival order.
3. Show long waits in every tier and alert a supervisor at a configurable limit. After a configured number of consecutive routine booked calls with walk-ins waiting, offer the oldest eligible routine walk-in before another routine booking. Urgency always wins. Log manual skips, reassignment, priority changes and the ordering policy revision.
4. **Call next** locks the short-lived branch dispatch row, recomputes eligibility using current state and reserves exactly one token for a clinician. **Start** confirms identity, provider and available chair, opens one encounter and updates the board in one commit. Two doctors racing for the same token cannot both succeed. Separate planned calendar reservations from live chair occupancy. Warn and require explicit resolution when a walk-in would run into a reserved slot.
5. Waiting → called → in care → completed. Called → deferred → waiting preserves original arrival and records recall attempts. Waiting, called or deferred may exit as left/cancelled with a reason. If a person leaves during care, close the encounter with documented disposition. A wrong completion requires a supervisor-reviewed correction event, conflict check and restored operational state without altering signed documents.

**Finish** records end of chair time, releases resources, marks the linked appointment fulfilled, strikes through the entry and opens checkout or a no-charge close. Capture an explicit plan for unfinished notes, prescriptions and follow-up. Keep unsigned work assigned and visible on the close report. Completion, document signing and payment are separate facts.

## History, next visit and reminders

Patient header shows confirmed identity, active alerts and next noncancelled future appointment. Timeline combines visits, tooth events, plans, prescriptions and amendments, released files, estimates, bills, payments and appointment changes with role filters. Keep previous versions available to authorized reviewers.

At finish, book the next visit or create a recall task with owner, due window and reason. Booking from that task links it and suppresses duplicate outreach. Cancellation reopens it if still needed. A morning doctor agenda plus configurable near-visit inbox alerts work without SMS. For example, remind the doctor 15 minutes before and send an opted-in patient a minimal notice 24 hours before. For a near-term booking skip elapsed reminders. Use the branch zone, recipient quiet hours and verified channel.

| Failure | Response |
|---|---|
| Rescheduled twice or clinician changed | Key intent by appointment, schedule revision, recipient, channel and offset. Recheck current revision and recipient immediately before dispatch. |
| Cancellation races with transmission | Suppress pending jobs. A message already accepted by a provider cannot be recalled reliably. Queue a correction notice and keep current status in the portal. |
| Provider times out | Use provider deduplication or reconcile delivery status before retry. Cap retries, honor opt-out, surface failures in staff inbox. Never send clinical content to a shared number by default. |
| Unacknowledged urgent flag or overdue follow-up | Escalate to named cover, track acknowledgement separately from resolution and review at shift handoff. Do not rely on push delivery for urgent care. |
| Connection drops | Mark board stale with last refresh time. Disable remote claims and use [downtime procedure](09-operations.md). Refresh authoritatively before resuming. |
