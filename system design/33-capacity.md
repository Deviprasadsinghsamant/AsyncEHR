# Cost, speed and capacity

Measured on 31 December 2026 for release `630396c`. Live figures come from Google Cloud metrics and logs. Visit and load figures come from fictional data on a local copy. Nothing in production was changed. Findings 1 to 3 have since been fixed in the code and apply from the next release.

## Findings

1. **Offline backup stops at 10,000 records per clinic.** `operations/recovery.py` refuses anything larger. A simple visit creates about 28 records, so a clinic with 40 visits a day reaches the limit after about 350 visits, or 9 working days. It refuses cleanly and does not write a partial copy. Managed backups are off, so this is the only backup.

   **Fixed.** Backups are written in parts with no size limit. A rehearsal with 342,000 records took 54 seconds to write and 25 seconds to check on a local computer.
2. **Three slow AI requests can hold up everyone.** The public service runs one copy and handles three requests at a time. Each call to the AI provider can take up to 30 seconds. This comes from the settings.

   **Fixed.** Two AI requests run at a time out of eight places. Others are turned away uncounted, and the browser keeps the recording and asks again. In a local test with four AI requests of 12 seconds each, the slowest ordinary request fell from 11.1 to 0.1 seconds. Two password checks run at a time as well. With eight requests at once and the largest reports being processed, memory peaked at 329 of 512 MB.
3. **The first visit after a quiet spell waits about 6 seconds.** Loading the Python app takes nearly all of it. The page itself also comes from the app, so nothing appears until it is awake. There were 47 such starts in 14 days.

   **Fixed for pages.** Firebase Hosting serves them without the app. In a local test with a 6-second wake-up, the first content appeared in 0.1 seconds instead of 6.6. Clinic data still waits for the app. The optional [keep-awake job](31-stabilisation.md#keep-the-app-awake) addresses that and is off.
4. **Every field is indexed, but the app never searches by field.** The indexes add storage and work to each save.

## Work per visit

| Step | Reads | Writes |
| --- | --- | --- |
| Walk-in | 10 | 6 |
| Start | 17 | 7 |
| Open | 9 | 2 |
| Each autosave | 10 | 4 |
| Sign | 11 | 10 |
| View and share a document | 16 | 6 |
| Finish | 21 | 17 |
| **Whole visit with four autosaves** | **about 122** | **about 63** |

A visit stores about 17 KB in 28 records, before indexes. Lab work, billing and ward care add more. An open staff screen reads 6 records a minute even when nothing has changed.

## Cost per clinic

The example has 40 visits a day, 26 days a month, and four staff screens open for 8 hours. "Everything on" adds one waiting-room TV and five patients watching their queue.

| | Screens only | Everything on |
| --- | --- | --- |
| Database reads a day | 16,400 | 54,800 |
| Database writes a day | 2,500 | 2,500 |
| Clinics within the free allowance | 2 to 3 | just under 1 |
| Cost once the free allowance is used | about US$0.6 a month | about US$2 a month |

Costs use double Google's lowest listed database price, because the Mumbai price could not be confirmed. They exclude AI, SMS, storage growth, tax and support. Free allowances are shared by the whole project. Exceeding them adds charges and does not stop the service. Turning on the economical queue setting reduces screen refreshes and stops automatic patient refreshes.

## Capacity

Ordinary traffic for 50 busy clinics ran without errors on one local processor core, with 95% of requests under 0.25 seconds. Live password checks take about 2.5 times longer than local ones, so plan for about 20 busy clinics on the current single copy. The request limit is reached first: 360 requests a minute is about 13 busy clinics. AI requests, uploads and many people signing in together were not part of this test.

## Record growth

| Record | Growth | Practical limit |
| --- | --- | --- |
| One clinic's day | 1.1 KB a visit | about 720 visits in a day |
| One patient's chart | 0.4 KB a visit | about 2,000 visits |
| One patient's account | 0.5 KB a visit | about 1,500 visits |
| Order and account lists | Split every 32 entries | none found |

These limits are well beyond normal clinic use. Signed documents are separate records. Audit entries add about 8 records a visit and are never removed.

## Options

| Change | Effect | Cost |
| --- | --- | --- |
| Contact the public service every 5 minutes | Removes most slow starts. The private service gets this from the reminder job and had no quiet-period restarts in 14 days. | Expected to be free. Google allows three scheduled jobs per billing account. |
| Keep one copy always on | Avoids most slow starts | about US$9.70 a month |
| Turn off unused indexes | Less storage and faster saves | Free |

Prices were read from Google's [Firestore](https://cloud.google.com/firestore/pricing), [Cloud Run](https://cloud.google.com/run/pricing), [Scheduler](https://cloud.google.com/scheduler/pricing) and [Firebase](https://firebase.google.com/pricing) pages.
