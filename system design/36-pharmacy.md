# Outpatient pharmacy

A clinic's own medicine shop: buying, stock, counter sales, returns and the registers the law asks for. Tested with fictional data only.

**Before the first real sale**

- The pharmacy needs its own drug licence and a registered pharmacist at the counter. The app does not replace either.
- An accountant must approve the bill format, GST rates, rounding and credit notes. The GST invoice rules behind them have not been checked against the official text.
- GST rates, HSN codes and prescription rules are typed in by the pharmacy. No medicine list ships with the app.

## Set up

1. The owner invites a **Pharmacist** in the organisation console.
2. A facility manager opens **Team & services → Diagnostics, billing & pharmacy access** and gives the pharmacist access until a date.
3. The manager fills in **Pharmacy → Settings**: licence numbers, pharmacist, GST status, letters for bill numbers, highest discount, days for returns and the amount above which an order needs approval.
4. The pharmacist adds medicines one by one or by pasting a spreadsheet, links them to the clinic's prescribing list, and enters **Opening stock**.

| Who | What they can do |
|---|---|
| Pharmacist with access | Sell, take returns, receive, order, count and set aside stock |
| Facility manager | Settings, approve orders and pharmacy till differences, record supplier payments, read reports |
| Finance supervisor | Approve orders and till differences, record supplier payments, read reports |
| Doctor | Nothing in the pharmacy. Signed prescriptions reach it on their own |

## At the counter

1. Count the cash and open the till.
2. Prescriptions signed today appear in a list. Earlier ones are found by the patient's mobile number, up to six months back. The pharmacist sees the prescription and allergies, not the rest of the chart.
3. Choose the stock for each line. The batch that expires first is used unless another is chosen. Expired stock cannot be sold.
4. Take the payment, confirm it and print. The bill also goes to the patient's record and portal.

- Medicines marked Schedule H or H1 need a prescription, the patient's address and the doctor's name and address. An outside prescription can be entered by hand.
- Giving something not linked to the prescribed medicine needs the name of the doctor who agreed.
- A prescription can be filled in parts. Filling it again needs the doctor's repeat instruction.
- If a doctor cancels a prescription, it cannot be filled any more. If some was already given, the doctor is told to call the patient.
- A part pack is charged by the unit. The total is rounded down to a whole rupee, so a bill never goes above the MRP.
- Returned medicine is set aside by default. The pharmacist can put it back on sale only after checking it.
- A till that does not match needs a reason, and approval from a manager or the finance supervisor. Until then the clinic cannot close its day.
- Pharmacy money is part of the clinic's daily ledger, with its share shown separately.

## Stock and buying

- Each batch keeps its expiry, MRP, units, cost and history. **Find a batch** lists everyone who received it, for a recall.
- Expired batches show a warning until they are set aside. Only stock that was set aside can be destroyed or sent back.
- Orders start with medicines below their order level and count what is already on the way.
- A delivery is checked against the supplier's bill. The same bill number cannot be entered twice. Stock that expires within 90 days needs a confirmation.
- Scanning a pack's square code fills in the medicine, batch and expiry.
- Supplier payments are recorded after they are made. The app does not send money.

## Reports

Monthly sales, refunds, margin, GST by rate, purchases, losses and the Schedule H1 register. The register and the stock list can be downloaded for a spreadsheet. Registers are never deleted. The [records export](34-commercial.md) includes bills, stock, purchases and the H1 register.

## Limits

- **Schedule X medicines are not supported.** They need a bound register and locked storage.
- Ward stock is separate. There is no transfer between the two yet.
- No e-invoices, GST filing, credit sales, insurance billing or home delivery.
- Medicine interactions are not checked.
- Up to 3,000 medicines per facility.

## For developers

Code: [pharmacy](../backend/pharmacy), [routes](../backend/api/pharmacy.py), [screens](../frontend/src/pharmacy). The feature switch is `pharmacy.counter`. Returns, disposal and closing a till keep working when it is off.

Amounts are whole paise. The screen and server are tested against the same [worked examples](../tests/pharmacy_bills.json). Medicines are stored 60 to a record, so opening the counter for 600 medicines reads ten records, and a sale writes only the records it touches.

Checks: `python -m unittest tests.test_pharmacy` and, with the Firestore emulator installed, `python -m tests.emulator_tests --pharmacy`.
