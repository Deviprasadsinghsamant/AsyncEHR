# Designing for the first clinic

**Start with the handoff from dentist to reception.** A patient who finishes sitting two of five may still need a receipt, a booking and a requested scan. The practical question is whether the team can see who will do each task before the patient leaves.

## What is available now

The clinic can choose **Sections** or **Scroll**. See the [staff guide](../WORKFLOWS.md) for controls. Sections shows Notes, Assessment, Plan, Dental chart, Prescription and Tests one at a time. Plan and Prescription depend on the catalogue. The numbers show position only. A short visit can go straight from Notes to review.

- Both views use the same React components and draft. Changing sections keeps unfinished field values mounted. Only information committed to the draft survives leaving the visit. Keep the patient name and save state visible together.
- A dentist can save the initial layout for the clinic. The preference travels in the existing home response. Switching sections or trying another view needs no network request. A conflicting update from another device prompts a refresh.
- Related cards share a grid. Keep comparable headings and fields aligned. Keep lookup actions immediately below their inputs. Put long transaction lists below the summary. Use one column on phones.

## What to try next

These are proposed experiments, in priority order. The clinic can test the first two with paper sketches before writing more software.

| Priority | Moment | Proposed change | What to observe |
|---|---|---|---|
| 1 | Patient leaves the chair | After signing, offer a checkout summary with the amount due, next sitting, actual booking and outstanding requests. Show reception only the administrative tasks they can handle. Leave booking, charging and sharing as explicit actions. | Count missing follow-ups and times reception needs to call the dentist back. |
| 2 | Dentist returns after an interruption | Offer **Resume draft** on the active visit with the last successful save time. Reopen the last section where possible. Show patient identity and a warning if another device changed the draft. | Time from returning to the correct field. Check for wrong-chart opens and lost edits. |
| 3 | Family members share a mobile | Show possible matches before creating a new chart. Compare name and date of birth, with a clear path to register a different person. Never automatically link two patients. | Count duplicate charts, incorrect links and repeat typing. |
| 4 | Patient checks the next sitting | Put the next confirmed appointment, current balance and doctor-requested uploads in one short portal summary. Distinguish a target date from a booking. Offer a local language selected with the clinic. | Ask patients to explain when to return, how much is due and whether to bring a report. |
| 5 | A new staff member starts | Provide a five-minute role-specific rehearsal in the fictional demo. Cover one walk-in, rescheduling, a partial payment and a cash difference. | Count occasions when another staff member must step in. |

## One short pilot

1. Use fictional charts. Ask the dentist to try both views on a phone and the usual clinic device. Alternate which layout comes first. Try a simple follow-up and a longer case with a plan, a tooth finding and a report request.
2. Interrupt once after typing a test name. Switch views, return to the test, add it, save the draft and reopen it. Check the selected patient, prescription and tests before signing.
3. Have reception find two relatives sharing a number and reschedule the correct person. Walk through checkout with a partially paid invoice and an unbooked target date.
4. Record time, unnecessary taps, requests for help and omissions by task. Ask which screen they would keep open during a busy hour and why. Use aggregate notes only. No patient details, recordings or new analytics service are needed.
5. Fix any lost work, wrong-chart access or unexpected action first. Let the clinic choose the layout that works best for its mix of visits. Repeat the most troublesome task after one change to see whether it helped.
