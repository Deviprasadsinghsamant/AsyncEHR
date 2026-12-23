# Treatment estimates, checkout and daily collections

Maintain two financial domains. The platform charges subscribers. The clinic charges patients. Separate accounts, permissions, document sequences, payment credentials and reports.

## From procedure to receipt

| Record | Creation and changes |
|---|---|
| Procedure and fee | Manager defines internal code, name, applicable site scope, unit, duration, price, currency, tax class and effective interval. Branch override wins over tenant default. No overlapping effective fees for one scope. Version or retire, never overwrite history. |
| Treatment plan | Dentist selects a procedure, sites, phase, priority, alternatives, quantity and responsible provider. Each proposed item can be accepted, deferred or declined. Treatment consent has its own record. |
| Quote | Pull current prices for a draft. On issue snapshot descriptions, sites, quantities, rates, discount authorizations, tax rules, totals, validity and terms. Preserve alternatives separately. Acceptance binds selected lines and version. Changes produce a successor with a visible diff and fresh agreement. |
| Work performed | Record performer, date, units, patient, sites, plan link and outcome. Capture unplanned work with explicit approval. If an accepted fee is expired or scope has changed, resolve it with the patient before proceeding. |
| Invoice | Load unbilled completed items including consultation fees if applicable. Match accepted prices within agreed validity. Show differences for approval. Issue one numbered immutable invoice. One completion can be billed only once in the initial model. Use distinct completions for staged work. |
| Payment and receipt | Record cash received or provider-confirmed capture and allocate to invoices for the same patient and currency. Issue one receipt per successful payment, listing allocations and balance at that time. Split tender creates separate payment records. A pending payment has no receipt. |
| Correction | Credit note adjusts the amount billed. Refund returns money against an original payment. Use linked reversals and approvals, with a new reference. Retain void numbers, reasons and evidence. Reprint never takes payment. |

## Calculation rules

Use integer minor units for money, exact decimals for quantities and rates, a configured currency exponent and a versioned tax/rounding policy. Recalculate on the server. The following example assumes tax-exclusive pricing and rounding per line. Apply local fiscal rules before issue.

```text
gross = round(quantity × unit_price)
base = gross − approved_discount
total = base + round(base × tax_rate)
invoice_total = sum(line totals)
due = invoice_total − posted_credits − (allocated_captures − reversed_allocations)
```

Distribute document discounts deterministically across eligible lines and assign any rounding remainder by a stable line order. Prevent negative base, excess allocation, mismatched currency, duplicate capture and cumulative refunds above the captured amount. Handle any unapplied balance as explicit patient credit with its own ledger or reject overpayment in the pilot. A refund alone can reopen the debt. Pair it with a credit note when the clinic reduces the charge.

## Reconciliation example

Synthetic amounts in a two-decimal currency, no tax. A two-phase estimate is 1,200.00 + 800.00 = 2,000.00. Only the first phase is delivered. An approved discount of 100.00 makes the issued invoice 1,100.00.

| Day and event | Invoiced change | Cash movement | Balance due |
|---|---:|---:|---:|
| Mon • issue invoice | 1,100.00 | 0.00 | 1,100.00 |
| Mon • cash, receipt R1 | 0.00 | +600.00 | 500.00 |
| Tue • card capture, receipt R2 | 0.00 | +500.00 | 0.00 |
| Tue • credit note and matching refund | −100.00 | −100.00 | 0.00 |

Monday net collections are **600.00**, Tuesday **400.00** and total net billed is **1,000.00**. The unperformed 800.00 contributes nothing. A card settlement transfer later is not another collection.

## Today's dashboard and close

- **Net collected** = confirmed cash and electronic captures posted today less successful refunds and payment reversals posted today, by collecting branch, currency and tender. Exclude pending, failed and duplicate events. Report processor fees, payouts and chargebacks distinctly with a documented reconciliation rule to avoid counting a reversal twice.
- **Net invoiced** = invoices issued today less credits posted today. Show total open receivables as of now, aged by due date. Attribute work to performing clinicians separately from cash attribution. Only authorized roles see amounts.
- Calculate the business day as [local midnight, next local midnight) converted to UTC. Keep occurrence, posting and settlement times. Lock closed periods and post late adjustments with original references. Show last refresh and drill-down to source entries. Rebuild summaries from posted entries.
- Close each shift with opening float, expected cash, counted cash, variance, reason and reviewer. Reconcile gateway events to captures and payouts. Track unresolved items in an owned queue. Keep tenant subscription income entirely outside this report.

## Document contract

Issue from an immutable source version. Include legal entity, branch, document type, unique series and number, local date, currency, patient reference, relevant line details and required tax identity. Quote shows expiry and acceptance, invoice shows charges and terms, receipt shows masked payment reference, tender, amount, allocations and resulting balance. Avoid unnecessary clinical detail in payment documents. Use authorized links with no public patient data. Show correction links and render status. Keep printable and accessible versions consistent.

Use a transactionally locked number series scoped by legal entity, document type and fiscal period where required. Never reuse voided numbers. Store issue snapshot, template version, output checksum, file key and print/release history. External fiscal clearance, if required, is an explicit pending state before final issue.
