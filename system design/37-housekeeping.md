# Housekeeping, linen and medical waste

Cleaning rounds, requests, beds after a patient leaves, linen and laundry, and the medical waste register for one facility. Tested with fictional data only.

**Before the first real day**

- Your infection control lead must confirm the places, risk groups, times and checklists. The ones shown first follow the health ministry's Kayakalp guidelines and are only a starting point.
- Ask your state pollution control board what the waste rules require from you. The register follows the Bio-Medical Waste Management Rules, 2016. Later amendments have not been checked.
- The app keeps records. It does not send anything to the board, the collector or your website.

## Set up

1. The owner invites a **Housekeeping** login in the organisation console. In a small clinic, a nurse or receptionist can do this work instead.
2. A facility manager opens **Housekeeping → Settings** and sets the time targets.
3. The manager adds the places to clean, with a risk group, times and a checklist. **Print the plan** gives a sheet for the wall, or for use when the internet is down.
4. The manager chooses who can record cleaning, until which date, and who is a supervisor.
5. The manager adds cleaning staff by name. They need no login. Their waste training, health check and vaccine dates can be kept here, and missing ones are shown.

| Who | What they can do |
|---|---|
| Any staff member | See the rounds, ask for cleaning and cancel their own request |
| Person with access | Record rounds and requests, mark beds as cleaned, move linen, record waste |
| Supervisor | Also check rounds, correct registers, count and discard linen, read reports |
| Facility manager | Everything above, and settings |

The Housekeeping role never sees patient records. Bed lists show the ward, bed and whether the room was used for isolation, not the patient.

## Every day

- **Rounds** can be recorded from two hours before the set time. More than an hour after it, they count as late. Yesterday's rounds can still be entered with a reason.
- **Partly done** records what was left out and why.
- A second person checks the place. Nobody can check a round they cleaned or recorded. **Send back** creates an urgent request.
- A round recorded by mistake can be taken back with a reason, until someone has checked it.
- **Requests** for spills and blood are always urgent. The list shows when each should be finished.
- **Regular jobs**, such as pest control, come back after the chosen number of days.
- **Beds**: when a patient leaves, the bed appears in the list. Housekeeping marks it as cleaned. A nurse looks at it, then makes it available or sends it back. Ward care is not open to live clinics yet, so this list stays empty for them.

## Linen

Every piece is always in one place: the store, a ward or room, the used or soiled bag, a laundry, or the torn pile. Each move is written to the register.

- A linen round records what was collected and what was given in one step.
- Soiled linen goes to an outside laundry only after staff confirm that it was disinfected here.
- A load stays open until every piece is back, or a supervisor records the rest as not returned.
- A count that differs from the record needs a reason.
- **Sets** compares the total with the usual amount in use. Kayakalp asks for at least four sets and prefers six.

## Medical waste

- Bags are recorded by colour and weight, and can carry their bar codes.
- Yellow bags are marked after 36 hours. After 48 hours the page explains what the rules ask for.
- A hand-over records the collector, vehicle and receipt.
- A correction keeps the old figures and the reason. Nothing is deleted.
- The monthly record can be printed or downloaded. The yearly table gives the weights that Form IV asks for. Staff fill in and send the form.

Report a needle injury or a waste accident under **Safety & feedback**.

## Limits

- No ready-made list of places or linen types.
- No printing of bar code labels, and no link to the collector's or the government's tracking system.
- No purchase orders or costs for linen and cleaning supplies.
- Up to 150 places, 60 linen types and 60 linen places for each facility, 1,000 waste entries a month and 500 waiting for the collector.

## For developers

Code: [housekeeping](../backend/housekeeping), [routes](../backend/api/housekeeping.py), [screens](../frontend/src/housekeeping). The feature switch is `facility.housekeeping`. Finishing requests, moving linen and recording waste keep working when it is off.

One record holds all rounds of a day, so recording a whole floor is one write. Pages are read when they open, after a change, and when someone returns to them after a minute. There is no timer. A monthly report reads one record a day.

Checks: `python -m unittest tests.test_housekeeping` and, with the Firestore emulator installed, `python -m tests.emulator_tests --housekeeping`.

Sources: [2016 waste rules, in the Punjab health department's agreement](https://phsc.punjab.gov.in/sites/default/files/2019-08/9201661145414BMWAgreement2016.pdf), [Kayakalp guidelines](https://qps.nhsrcindia.org/sites/default/files/2022-03/Implementation%20Guidebook%20for%20Kayakalp%20.pdf), [national infection control guidelines, 2020](https://cdn.who.int/media/docs/default-source/searo/india/antimicrobial-resistance/ipcguidelines-web-sep2020.pdf).
