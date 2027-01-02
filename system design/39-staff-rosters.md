# Staff rosters, leave and attendance

Weekly duty rosters, leave, shift swaps, cover and attendance for one facility. Tested with fictional data only.

**Before the first real week**

- Your manager must confirm the shifts, the number of people each shift needs, the types of leave and the limits. What you see first is only a starting point.
- Ask your accountant or labour adviser which working-hour rules apply to you. States have their own rules, and doctors and managers may be treated differently from other staff.
- The app keeps the roster and the times. It does not calculate pay and sends nothing to the government.

## Set up

1. A facility manager opens **Roster & leave** and chooses how the clinic works: three shifts, two sittings or one day shift. Everyone with a login can be added at once, in teams by role.
2. Under **Settings**, correct the shifts. A shift that ends earlier than it starts ends on the next morning. **On call** means the person waits at home, and it does not count as working hours.
3. For each team, enter how many people each shift needs, on usual days and on holidays.
4. Add people who have no login, such as ward attendants and guards. Names from the housekeeping list can be taken over.
5. For each person, a usual shift, a weekly day off and "no duty between 7 pm and 6 am" make planning quicker.
6. Choose roster leads, such as a nurse in charge, for the teams they plan and until which date.

| Who | What they can do |
| --- | --- |
| Any staff member | See published rosters and who is on duty now |
| Person on the roster | Also sign in and out, ask for leave, swap a shift, offer to take an open one |
| Roster lead | Plan and publish, answer requests, record attendance and read reports for their teams |
| Facility manager | Everything above for every team, and settings |

Someone who works alone can leave this page as it is. A doctor who runs the clinic is the manager here too, and can approve their own leave.

## Plan a week

- Choose a shift, then tap the days. Tap again to clear. **Add as a second shift** gives someone two shifts in a day.
- **Fill usual shifts** uses each person's usual shift and day off. **Fill open shifts for me** gives the remaining shifts to people with the fewest hours, within every limit. It leaves a shift open when nobody fits.
- **Repeat this week** copies it up to six weeks ahead. Shifts can take turns, for example morning, evening, night.
- The page warns about hours in a day and week, days and nights in a row, rest between shifts, duties outside the hours someone can work, and shifts with too few people. These do not stop you. Two shifts that overlap do, also when one is at another facility of the clinic.
- Outpatient hours from **Team & services** are shown beside each doctor's shifts, so nobody enters them twice. They are not shifts. Give a doctor a shift as well if you want attendance compared with the plan.
- Staff see a week only after **Publish**. Later changes stay hidden until you publish again, and are then listed with the earlier shift. Days that are over cannot be changed.
- **Print** gives a sheet for the notice board.

## Leave, swaps and cover

- Staff ask for leave on **My duties**. The lead sees the days left, who else is away and which shifts would be short.
- Approved leave shows on the roster at once. Shifts left with too few people are offered to the team.
- Approving a doctor's full day of leave also closes their outpatient hours on those days. It is refused while patients are booked or waiting. Move them first. A half day does not close outpatient hours.
- In a swap, the colleague answers first and the lead approves, unless the clinic has turned approval off. A swap that makes shifts overlap is refused.
- The app counts leave by year, from January or April. Days off and holidays inside a leave can be counted or left out. It does not work out earned leave by itself. Add earned or carried-over days with **Change a balance**.

## Attendance

- Staff sign in and out on their phone. A night shift belongs to the day it began, also for someone who comes up to two hours early or after midnight.
- Nobody is called absent automatically. The lead records it.
- A lead can record or correct the last two months. A change needs a reason, and the earlier entry stays visible. Leads cannot correct their own times. A facility manager can.
- **Everyone else came as planned** records the planned times for a whole team after the shifts have ended.
- **Reports** gives planned and worked hours, hours over the daily limit, late days, absences, nights and leave for a month. Download it for your payroll sheet.

Phone alerts say only that the roster changed or that a request was answered, and never give a name.

## Limits

- The app does not check where someone was when they signed in. It has no location check and no fingerprint or card reader.
- Hours over the limit are counted for each day, not for the week or the quarter.
- A week runs from Monday to Sunday.
- No pay, overtime rates or statutory forms.
- Rosters, leave and attendance belong to one facility. Overlaps are checked across facilities, weekly hours are not added together.

## For developers

Code: [rosters](../backend/rota), [routes](../backend/api/rota.py), [screens](../frontend/src/roster). The feature switch is `facility.roster`. Signing out, answering requests and correcting attendance keep working when it is off.

One record holds a week of a facility, another a day of attendance, and one a year of each person's leave. Pages are read when they open, after a change, and when someone returns to them after a minute. There is no timer. A monthly report reads one record a day and one a week.

Checks: `python -m unittest tests.test_rota`, `node --test frontend/tests/roster.test.js` and, with the Firestore emulator installed, `python -m tests.emulator_tests --roster`.

## Working-hour rules read for the first limits

From a third-party copy of the [Occupational Safety, Health and Working Conditions Code, 2020](https://shramkanoon.com/codes/oshwc-code-2020), [in force since 21 November 2025](https://www.taxmann.com/post/blog/govt-notifies-enforcement-of-occupational-safety-health-working-conditions-code). The Gazette text has not been checked.

| Rule | Section | In the app |
| --- | --- | --- |
| 8 hours a day | 25 | First limit |
| No more than 6 days a week | 26 | First limit |
| Overtime only with consent, at twice the wage | 27 | Hours over the limit are counted. Consent and pay are not |
| A night shift counts to the day it began | 28 | Same |
| A notice of working periods on display | 31 | **Print** |
| One day of leave for 20 days worked, after 180 days in a year | 32 | Enter it as a balance |
| Registers of attendance and leave | 33 | Reports and the records export. Ask your adviser whether the form is enough |
| Women before 6 am and after 7 pm only with consent | 43 | A date for written consent for each person, and "no duty between 7 pm and 6 am" |

The 48-hour week, 10 hours between shifts and 6 nights in a row are our starting values, not quotations from the law.
