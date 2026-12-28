# Claudion4Saudi functional guide

**English** | [العربية](functional-guide.ar.md)

For functional consultants implementing advance payments for Saudi clients. Version 2.1, Frappe/ERPNext v16.

## 1. What the app is for

In Saudi Arabia, an advance received from a customer needs its own tax invoice, and the final
invoice must show that advance as a prepaid amount. ERPNext has no document for this.

Claudion4Saudi adds the **Advance Sales Invoice**. It is raised from a Sales Order, sent to
ZATCA, and later set against the final Sales Invoice.

| The client needs to | Use |
|---|---|
| Issue a tax invoice for an advance | Sales Order > **Create > Advance Sales Invoice** |
| Show the advance on the final invoice | Sales Invoice > **Get Advances Received** and **Fetch Advance Sales Invoice** |
| Invoice an order in stages by payment term | Sales Order > **Create > Partial Invoice** |

## 2. The process at a glance

```mermaid
flowchart TD
    A["Sales Order submitted"] --> B["Create > Advance Sales Invoice"]
    B --> C["Enter Paid Amount (before tax) and save"]
    C --> D["Submit the Advance Sales Invoice"]
    D --> E{"ZATCA enabled for the company?"}
    E -- Yes --> F["Sent to ZATCA: cleared or reported"]
    E -- No --> G["Submitted in ERPNext only"]
    F --> H["Goods delivered or service completed"]
    G --> H
    H --> I["Make the Sales Invoice from the same Sales Order"]
    I --> J["Get Advances Received (accounting)"]
    J --> K["Fetch Advance Sales Invoice (ZATCA)"]
    K --> L["Submit the Sales Invoice"]
    L --> M["ZATCA receives the invoice with the prepaid amount"]
```

## 3. Setup

| Item | Where | Notes |
|---|---|---|
| zatca_erpgulf installed and the company onboarded | ZATCA settings on the Company | Without it, an Advance Sales Invoice cannot be submitted |
| VAT template | Sales Taxes and Charges Template | Used on the Sales Order; the advance copies it |
| Bank or cash account | Chart of Accounts | Becomes **Account Paid To** on the advance |
| Default Advance Received Account | Company > Accounts | Optional. Decides whether the advance posts to the ledger |

### Ledger posting: on or off

This is the one decision to make with the client's accountant.

| | Default Advance Received Account is empty | Default Advance Received Account is set |
|---|---|---|
| Advance Sales Invoice | A tax document for ZATCA only | A tax document and the receipt of the money |
| Ledger entries | None | Posted on submit, reversed on cancel |
| How the money is recorded | Separately, with a Payment Entry | By the Advance Sales Invoice itself |
| Sales Order's Advance Paid | Not changed by this document | Updated |
| Final Sales Invoice | **Fetch Advance Sales Invoice** only | **Get Advances Received** and **Fetch Advance Sales Invoice** |

The account must be a liability account of type Receivable. ERPNext only offers such accounts
in that field.

## 4. Taking an advance

1. Open a submitted Sales Order.

   ![Sales Order with the Create button](images/sales-order.png)

2. Choose **Create > Advance Sales Invoice**. The form opens filled in from the order:
   customer, items, tax and a reference to the order.
3. Check **Paid Amount**, **Account Paid To**, and enter the cheque or reference number and
   date.
4. Check **Zatca Tax Category** and, for anything other than Standard, the exemption reason
   code.
5. Save, then submit.

### Paid Amount is the amount before tax

Paid Amount starts as the order's total before tax (after any discount). For a part advance,
lower it. On save, the items and the tax are scaled to it and the tax is added on top.

| Order | Paid Amount entered | Items | VAT | Grand Total |
|---|---|---|---|---|
| 1,000 + 150 VAT | 1,000 | 1,000 | 150 | 1,150 |
| 1,000 + 150 VAT | 200 | 200 | 30 | 230 |
| 1,000 + 150 VAT | 500 | 500 | 75 | 575 |

The tax row is completed automatically: Type becomes "On Paid Amount" and Add or Deduct
becomes "Add".

![Tax row and totals on a submitted Advance Sales Invoice](images/advance-tax-and-totals.png)

## 5. What happens on submit

```mermaid
flowchart TD
    A["Submit the Advance Sales Invoice"] --> B{"Default Advance Received Account set?"}
    B -- Yes --> C["Ledger: bank debit, advance credit, VAT credit"]
    C --> D["Sales Order's Advance Paid goes up"]
    B -- No --> E["No ledger entries"]
    D --> F{"ZATCA enabled for the company?"}
    E --> F
    F -- Yes --> G["Invoice sent to ZATCA"]
    G --> H["Zatca Status, UUID and QR code filled in"]
    F -- No --> I["Nothing sent"]
```

With ledger posting on, an advance of 200 + 30 VAT posts:

| Account | Debit | Credit |
|---|---|---|
| Bank or cash (Account Paid To) | 230 | |
| Advance received, against the Sales Order | | 200 |
| VAT | | 30 |

If the ZATCA submission did not go through, send it again from
**Zatca Phase-2 > Send invoice to Zatca** on the submitted document.

## 6. The final Sales Invoice

1. Make the Sales Invoice from the same Sales Order.
2. With ledger posting on, click **Get Advances Received**. The advance is listed next to any
   Payment Entries. Check the allocated amount.
3. Click **Fetch Advance Sales Invoice**. This fills the table ZATCA reads.
4. Save and submit.

```mermaid
flowchart TD
    A["Sales Invoice made from the Sales Order"] --> B["Get Advances Received"]
    B --> C["Advance listed with what is left of it"]
    C --> D["Fetch Advance Sales Invoice"]
    D --> E["Submit the Sales Invoice"]
    E --> F["Ledger: advance debit, VAT debit, Debtors credit"]
    F --> G["Outstanding = invoice total less the advance"]
    E --> H["ZATCA: prepaid amount = total of the advances"]
```

For an invoice of 1,150 with the 230 advance allocated, the set-off posts:

| Account | Debit | Credit |
|---|---|---|
| Advance received | 200 | |
| VAT | 30 | |
| Debtors, against the invoice | | 230 |

The customer then owes 920.

Rules:

- If only part of an advance is allocated, each amount is reduced in the same proportion, and
  the rest stays available for another invoice of the same order.
- An advance that is fully used is not offered again.
- To cancel, cancel the Sales Invoice first, then the Advance Sales Invoice.
- **Fetch Advance Sales Invoice** reads the Sales Order from the first item row, so the invoice
  must be made from the order.

## 7. Partial invoice

For an order with a payment schedule, such as 40% in advance and 60% on delivery, where the
client wants one Sales Invoice per payment term.

1. On the submitted Sales Order, choose **Create > Partial Invoice**.
2. Pick a payment term. Terms that already have an invoice are not offered.
3. A Sales Invoice opens for that share: each quantity is the order quantity multiplied by the
   term's percentage. Its items cannot be edited.

On the Sales Order, the payment schedule must add up to the grand total, or the order cannot
be saved.

A partial invoice is an ordinary Sales Invoice for part of the order. It is a different thing
from an Advance Sales Invoice, which is issued before anything is delivered.

## 8. Tax rules

| Order | What the advance shows |
|---|---|
| Standard 15% VAT | Paid Amount before tax, VAT added on top |
| Part advance | Items and every tax row scaled to Paid Amount |
| Discount on the order | Paid Amount starts at the net total after discount; tax follows the order |
| Prices that include tax | Paid Amount is the net amount; tax is shown separately and added on top |
| Two or more tax rows | Each row is scaled, and each posts to its own account |
| Fixed charge (Type "Actual") | Keeps its type and is scaled like the other rows |
| Zero-rated | Tax 0; Grand Total equals Paid Amount; no VAT ledger entry |
| No tax rows | No tax row on the advance |

## 9. Messages users may see

| Message | Meaning | What to do |
|---|---|---|
| Paid Amount is the amount before tax. It cannot be more than the total before tax of the order | An amount including VAT was typed in | Enter the amount before tax |
| Can only make payment against unbilled Sales Order | The order is already fully invoiced | No advance can be raised for it |
| Difference Amount must be zero | The amounts on the form do not agree | Save the form again so the amounts are recalculated, then submit |
| Ledger entries for an Advance Sales Invoice are supported in the company currency only | The bank or customer account is in another currency | Use company-currency accounts |
| Only X is left of Advance Sales Invoice Y | More was allocated than remains of that advance | Lower the allocated amount |
| Advance Sales Invoice Y has no ledger entries | It was submitted while ledger posting was off | It cannot be set off in the ledger; use Fetch Advance Sales Invoice only |
| No Sales Order found in the first item | The Sales Invoice was not made from a Sales Order | Make the invoice from the order |
| The sum of Payment Amounts in Payment Schedule must be X but it is Y | The order's payment schedule does not add up | Correct the schedule |
| Cannot cancel because it is linked with a Sales Invoice | The advance is used on a submitted invoice | Cancel the Sales Invoice first |

## 10. Points to agree with the client

- **Paid Amount is before tax.** Before version 2.1 it included tax. Draft advances made
  before 2.1 must be corrected before they are saved again.
- **Do not record the same money twice.** With ledger posting on, no Payment Entry is needed
  for the advance.
- **Two buttons on the final invoice.** Get Advances Received does the accounting. Fetch
  Advance Sales Invoice is what ZATCA reads. Both are needed when ledger posting is on.
- **Company currency only** for ledger posting.
- **Advances submitted before ledger posting was switched on** stay as tax documents only.

## Screenshots still to add

The two screenshots above are from a test site. These are not yet captured:

| File to add in `docs/images/` | What to capture |
|---|---|
| `create-menu.png` | Sales Order with the Create menu open, showing Advance Sales Invoice and Partial Invoice |
| `advance-form.png` | New Advance Sales Invoice, top of the form, with Paid Amount |
| `advance-ledger.png` | Accounting Ledger of a submitted advance (ledger posting on) |
| `get-advances.png` | Sales Invoice with the advance under Get Advances Received |
| `zatca-advances-table.png` | Sales Invoice after Fetch Advance Sales Invoice |
| `invoice-ledger.png` | Accounting Ledger of the final Sales Invoice, showing the set-off |
| `zatca-badge.png` | Advance Sales Invoice with the ZATCA status badge |
| `partial-invoice-prompt.png` | The Partial Invoice prompt with the payment terms |
