# Claudion4Saudi

**Functional guide for consultants**, with flowcharts and screenshots:
[English](claudion4saudi/docs/functional-guide.md) | [العربية](claudion4saudi/docs/functional-guide.ar.md)


ZATCA advance payment invoices for ERPNext in Saudi Arabia.

When a customer pays in advance against a Sales Order, Saudi e-invoicing rules require a tax
invoice for that advance, and the final invoice must then show the advance as a prepaid
amount. ERPNext has no document for this. Claudion4Saudi adds one, called
**Advance Sales Invoice**, and connects it to the Sales Order, the Sales Invoice and ZATCA.

Version 2 of this app does only this job. See [What changed in version 2](#what-changed-in-version-2)
if you are coming from version 1.

## Contents

- [What it adds](#what-it-adds)
- [Requirements](#requirements)
- [Installation](#installation)
- [How to use it](#how-to-use-it)
- [Ledger entries](#ledger-entries)
- [Upgrading from version 1](#upgrading-from-version-1)
- [What changed in version 2](#what-changed-in-version-2)
- [What changed in version 2.1](#what-changed-in-version-21)
- [For developers](#for-developers)
- [Support](#support)
- [License](#license)

## What it adds

| Where | What |
|---|---|
| New document | **Advance Sales Invoice**: records an advance received against a Sales Order, with the order's items and tax. Submitted to ZATCA when it is submitted in ERPNext. |
| Sales Order | **Create > Advance Sales Invoice**: starts an Advance Sales Invoice from the order. |
| Sales Order | **Create > Partial Invoice**: makes a Sales Invoice for one payment term of the order's payment schedule. |
| Sales Invoice | **Fetch Advance Sales Invoice** button and an advances table: lists the order's advance invoices on the final invoice, so ZATCA receives them as prepaid amounts. |
| Advance Sales Invoice | **Zatca Phase-2 > Send invoice to Zatca** button, the ZATCA status, UUID, QR code and response fields, and a status badge. |

## Requirements

- Frappe and ERPNext **version 15 or version 16**.
- [zatca_erpgulf](https://github.com/ERPGulf/zatca_erpgulf) installed on the same site. It does
  the ZATCA submission. Claudion4Saudi provides the documents and buttons; without
  zatca_erpgulf an Advance Sales Invoice cannot be submitted.

Version 2.0 was tested on the versions below. The ledger entries added in version 2.1 have
not been tested yet.

| | Frappe | ERPNext | Python | zatca_erpgulf |
|---|---|---|---|---|
| Version 15 | 15.132 | 15.129 | 3.12 | 3.0.1 |
| Version 16 | 16.68 | 16.64 | 3.14 | 3.0.1 |

## Installation

```
bench get-app https://github.com/ERPGulf/zatca_erpgulf
bench get-app https://github.com/ERPGulf/claudion4saudi

bench --site your-site install-app zatca_erpgulf
bench --site your-site install-app claudion4saudi

bench build --app claudion4saudi
```

Then restart the bench.

Install zatca_erpgulf first. The app must keep the name `claudion4saudi`: zatca_erpgulf looks
for it by that name before it handles advance payments.

## How to use it

### 1. Take an advance against a Sales Order

1. Open a submitted Sales Order.
2. Choose **Create > Advance Sales Invoice**. A new Advance Sales Invoice opens, filled in from
   the order: customer, amount, items, tax and a reference to the order.
3. Set **Paid Amount**, the account it was paid into, and the cheque or reference number
   and date.
4. Save and submit.

**Paid Amount is the amount before tax.** It starts as the order's total before tax. For a
part advance, lower it. On save, the items and the tax are scaled to it and the tax is added
on top:

| Order | Paid Amount entered | Invoice shows |
|---|---|---|
| 1,000 + 150 VAT | 1,000 | Items 1,000, VAT 150, total 1,150 |
| 1,000 + 150 VAT | 200 | Items 200, VAT 30, total 230 |

Paid Amount cannot be more than the order's total before tax. The tax row's Type and
"Add or Deduct" are filled in automatically.

If ZATCA is enabled for the company, the invoice is sent to ZATCA on submit. The result is
shown in the **Zatca Status** field and the badge on the form. If the submission did not go
through, send it again with **Zatca Phase-2 > Send invoice to Zatca**.

If ZATCA is not enabled for the company, the document is submitted in ERPNext and nothing is
sent.

### 2. Show the advance on the final invoice

1. Make the Sales Invoice from the same Sales Order in the usual way.
2. Click **Fetch Advance Sales Invoice**. The submitted advance invoices for that order are
   listed in the advances table, with their amount, date, time and ZATCA UUID.
3. Save and submit the Sales Invoice. zatca_erpgulf includes the advances as prepaid amounts
   in what it sends to ZATCA.

The button reads the Sales Order from the first item row of the invoice, so the invoice must
be made from the order.

### 3. Invoice an order in parts

Use this when the order has a payment schedule (for example 40% in advance, 60% on delivery)
and you want one Sales Invoice per payment term.

1. Open a submitted Sales Order that has payment terms.
2. Choose **Create > Partial Invoice** and pick a payment term. Terms that already have an
   invoice are not offered again.
3. A Sales Invoice opens for that share of the order: each item's quantity is the order
   quantity multiplied by the term's percentage. The items of a partial invoice cannot be
   edited.

On the Sales Order, the payment schedule must add up to the order's grand total, or the order
cannot be saved.

## Ledger entries

Posting to the ledger is switched on per company, by filling in **Default Advance Received
Account** on the Company (Accounts tab). ERPNext only offers accounts of type Receivable
under Liabilities for that field.

**While that field is empty, nothing is posted**: the Advance Sales Invoice is a tax document
for ZATCA only, and the money is recorded separately, as before version 2.1.

With the account set:

**When an Advance Sales Invoice is submitted** (200 + 30 VAT received):

| Account | Debit | Credit |
|---|---|---|
| Bank or cash (Account Paid To) | 230 | |
| Advance received, against the Sales Order | | 200 |
| VAT | | 30 |

The Sales Order's Advance Paid goes up by 230. Cancelling the document reverses all of it.

**On the final Sales Invoice**, the advance appears under **Get Advances Received**, next to
any Payment Entries and Journal Entries. When the invoice is submitted:

| Account | Debit | Credit |
|---|---|---|
| Advance received | 200 | |
| VAT | 30 | |
| Debtors, against the invoice | | 230 |

So the customer owes the invoice total less the advance, and the advance account is cleared.
If only part of an advance is allocated, each amount is reduced in the same proportion, and
the rest stays available for another invoice of the same order. Cancelling the Sales Invoice
reverses these entries.

Points to know:

- **Do not also record the same money with a Payment Entry.** With ledger posting on, the
  Advance Sales Invoice is the receipt.
- **Two tables on the final invoice.** Get Advances Received does the accounting. Fetch
  Advance Sales Invoice fills the table ZATCA reads. Use both.
- An Advance Sales Invoice that is allocated on a submitted Sales Invoice cannot be cancelled
  until that invoice is cancelled.
- Ledger posting works in the company currency only.
- An Advance Sales Invoice submitted before the account was set has no ledger entries and is
  not offered under Get Advances Received.

## Upgrading from version 1

Pull the new version and run:

```
bench --site your-site migrate
bench build --app claudion4saudi
```

Then restart the bench.

What happens to a site that had version 1:

| | After the upgrade |
|---|---|
| Advance Sales Invoice records | Not touched. |
| Rate-detail tables on Quotation and Purchase Invoice | Removed by the migrate. |
| Item Location | Removed from the desk by the migrate. Its records stay in the database. |
| Fields version 1 added to other documents (supplier CR number, Arabic names, RFQ reference, company links and others) | Stay on the site as they are, with their data. New installations no longer get them. |
| Desk themes | The theme list and each user's chosen theme are not changed, but the Claudion stylesheets are no longer in this app. Install erpgulf_themes to keep the themes. |
| "Accounts Receivable Summary - Claudion" and "test report1" | Stay in the report list but no longer work. Both were empty. |

Before upgrading:

- **If your users are on a Claudion theme**, install
  [erpgulf_themes](https://github.com/ERPGulf/erpgulf_themes) on the site first. It needs
  Frappe 16.50 or later. On version 15 there is no replacement, so the desk goes back to the
  standard Frappe look.
- **If you use Item Location**, do not upgrade until it has been moved to another app.

## What changed in version 2

Everything that was not part of the advance payment feature was taken out.

| Removed | Where it is now |
|---|---|
| Desk themes (Claudion Day, Claudion Night and others) | [erpgulf_themes](https://github.com/ERPGulf/erpgulf_themes) |
| Last transactions and rate-detail tables on Quotation and Purchase Invoice | Removed |
| Item Location | Removed |
| Extra fields on Supplier, Item, Item Group, Customer, Sales Person, Delivery Note, Quotation and Sales Invoice Item | No longer installed by this app |
| CSV invoice import and PDF-to-JSON web endpoints | Removed. Both could be called without logging in. |
| "Accounts Receivable Summary - Claudion" and "test report1" reports | Removed |

General add-ons for Claudion clients live in
[claudion-addons](https://github.com/ERPGulf/claudion-addons).

Fixed in version 2:

- The app installs on ERPNext version 16. Version 1 imported a function that version 16 no
  longer has.
- **Create > Advance Sales Invoice** works on current version 15 and 16 releases. Version 1
  looked for a bank account function in a file ERPNext had moved it out of.
- **Create > Advance Sales Invoice** no longer fails for a Sales Order with no tax rows.
- Posting time is filled in on version 16. Without it, the ZATCA submission of an advance
  invoice failed.

## What changed in version 2.1

Adapted from a contribution by Usman
([pull request #1](https://github.com/ERPGulf/claudion4saudi/pull/1)).

- **Paid Amount is now the amount before tax.** Before 2.1 it was pre-filled with the order's
  grand total including tax. Draft Advance Sales Invoices made before 2.1 must have their
  Paid Amount corrected before they are saved again.
- Part advances: items and tax are scaled to Paid Amount, so the amounts sent to ZATCA are
  those of the advance, not of the whole order.
- The tax row is completed automatically, so the form saves without editing it.
- Optional ledger entries, Sales Order advance tracking and set-off on the final Sales
  Invoice. See [Ledger entries](#ledger-entries).
- The app now replaces the Sales Invoice class (`override_doctype_class`). Only one app on a
  site can do that, so it cannot be combined with another app that replaces it too.

Not taken from the contribution: the filter that hid Payment Entries whose remarks did not
name the Sales Order, and the replacement of an ERPNext function for the whole bench.

## For developers

```
claudion4saudi/
  hooks.py                          form scripts, Sales Invoice class, the ZATCA submit hook, fixtures
  advance_sales_invoice_.py         builds an Advance Sales Invoice from a Sales Order
  advance_in_sales_invoice.py       Sales Invoice class: offers advance invoices, sets them off on submit
  patch.py                          get_advance_sales_invoices (Fetch button)
  deposit_invoice/                  Partial Invoice from a Sales Order
  fixtures/custom_field.json        the fields this app adds
  claudion4saudi/doctype/
    advance_sales_invoice/          the document, its form script and controller
    advance_sales_invoice_item/     items copied from the Sales Order
    advance_sales_invoice_table/    advances table on the Sales Invoice
  public/js/                        Sales Order, Sales Invoice and ZATCA button scripts
```

- Advance Sales Invoice is modelled on ERPNext's Payment Entry and uses its child tables
  (Payment Entry Reference, Payment Entry Deduction, Advance Taxes and Charges).
- The ZATCA code is in zatca_erpgulf, in `zatca_erpgulf/zatca_erpgulf/advance_payment.py`.
  This app calls `zatca_background_on_submit` when an Advance Sales Invoice is submitted and
  `zatca_background` from the form button.
- Fields added to standard documents: `custom_fetch_advance_sales_invoice`,
  `custom_advances_copy` and `custom_sales_order_payment_term` on Sales Invoice, and
  `custom_item_tax_template` on Payment Entry Reference.
- Fixtures are the Custom Fields whose module is "Claudion4Saudi".

## Support

support@erpgulf.com

## License

MIT